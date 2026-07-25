"""High-level evidence-atlas orchestration."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from threading import RLock
from typing import Any, Iterable

from .assembly import AssemblyResult, assemble_fragments
from .delta import scene_hash
from .demo_data import DEMO_CRS, make_demo_fragments
from .matching import MatchingConfig, generate_hypotheses
from .models import (
    DeltaOperation,
    MapDelta,
    MapFragment,
    MapSceneSpec,
    MatchHypothesis,
)
from .scene import build_scene, scene_bounds
from .serialization import to_jsonable
from .store import SceneStore


SCENE_ID = "geoweave-demo"


def _asset_manifest(fragments: Iterable[MapFragment]) -> dict[str, Any]:
    return {
        fragment.id: {
            "uri": fragment.source_uri,
            "provenance": fragment.provenance,
        }
        for fragment in fragments
    }


def scene_delta(
    base: MapSceneSpec,
    target: MapSceneSpec,
    *,
    delta_id: str,
    author: str,
) -> MapDelta:
    """Create a deterministic feature-ID delta from two scene snapshots."""

    operations: list[DeltaOperation] = []
    for feature_id in sorted(set(base.features) - set(target.features)):
        operations.append(DeltaOperation("delete", feature_id))
    for feature_id in sorted(target.features):
        target_feature = target.features[feature_id]
        if (
            feature_id not in base.features
            or base.features[feature_id] != target_feature
        ):
            operations.append(
                DeltaOperation("upsert", feature_id, target_feature)
            )

    # A rebuild is itself an auditable event. If inference is deterministic and
    # no feature changed, repeat one idempotent upsert so the new revision can be
    # represented without inventing hidden state.
    if not operations and target.features:
        first_feature_id = sorted(target.features)[0]
        operations.append(
            DeltaOperation("upsert", first_feature_id, target.features[first_feature_id])
        )
    if not operations:
        raise ValueError("cannot create a delta between two empty scene revisions")

    return MapDelta(
        delta_id=delta_id,
        base_revision=base.revision,
        new_revision=target.revision,
        author=author,
        operations=tuple(operations),
        created_at=datetime.now(timezone.utc),
        base_hash=scene_hash(base),
        new_hash=scene_hash(target),
    )


class EvidenceAtlas:
    """Own one fragment dataset, its assembly evidence, and scene history."""

    def __init__(
        self,
        fragments: Iterable[MapFragment],
        *,
        scene_id: str = SCENE_ID,
        crs: str = DEMO_CRS,
        truth: dict[str, tuple[float, float]] | None = None,
        matching_config: MatchingConfig | None = None,
    ) -> None:
        self.fragments = tuple(fragments)
        if not self.fragments:
            raise ValueError("an evidence atlas requires at least one fragment")
        if len({fragment.id for fragment in self.fragments}) != len(self.fragments):
            raise ValueError("fragment IDs must be unique")
        if any(fragment.crs != crs for fragment in self.fragments):
            raise ValueError("all MVP fragments must use the atlas CRS")
        self.scene_id = scene_id
        self.crs = crs
        self.truth = dict(truth or {})
        self.matching_config = matching_config or MatchingConfig()
        self.store = SceneStore(
            [
                MapSceneSpec(
                    scene_id=scene_id,
                    crs=crs,
                    revision=0,
                    features={},
                    assets=_asset_manifest(self.fragments),
                )
            ]
        )
        self._lock = RLock()
        self._assembly: AssemblyResult | None = None
        self._hypotheses: tuple[MatchHypothesis, ...] = ()
        self._built_at: datetime | None = None
        self.rebuild(author="demo-bootstrap")

    @classmethod
    def demo(cls) -> "EvidenceAtlas":
        fragments, truth = make_demo_fragments()
        return cls(fragments, truth=truth)

    @property
    def assembly(self) -> AssemblyResult:
        if self._assembly is None:
            raise RuntimeError("atlas has not been assembled")
        return self._assembly

    @property
    def hypotheses(self) -> tuple[MatchHypothesis, ...]:
        return self._hypotheses

    def rebuild(self, *, author: str = "demo-user") -> MapSceneSpec:
        """Re-run matching and assembly, then append one auditable scene delta."""

        with self._lock:
            candidates = generate_hypotheses(
                self.fragments, config=self.matching_config
            )
            assembly = assemble_fragments(
                self.fragments,
                candidates,
                anchor_id=sorted(fragment.id for fragment in self.fragments)[0],
                min_confidence=max(0.70, self.matching_config.min_confidence),
            )
            accepted_ids = {
                hypothesis.id for hypothesis in assembly.accepted_hypotheses
            }
            all_hypotheses = tuple(
                replace(
                    hypothesis,
                    accepted=hypothesis.id in accepted_ids,
                )
                for hypothesis in candidates
            )

            current = self.store.get(self.scene_id)
            target = build_scene(
                scene_id=self.scene_id,
                crs=self.crs,
                fragments=self.fragments,
                placements=assembly.placements,
                hypotheses=all_hypotheses,
                revision=current.revision + 1,
            )
            delta = scene_delta(
                current,
                target,
                delta_id=f"demo-build-{target.revision}",
                author=author,
            )
            updated = self.store.apply_delta(self.scene_id, delta)
            self._assembly = assembly
            self._hypotheses = all_hypotheses
            self._built_at = datetime.now(timezone.utc)
            return updated

    def scene_payload(self) -> dict[str, Any]:
        scene = self.store.get(self.scene_id)
        payload = scene.to_dict()
        payload["hash"] = scene_hash(scene)
        payload["bounds"] = scene_bounds(scene)
        return payload

    def assembly_payload(self) -> dict[str, Any]:
        placements = self.assembly.placements
        fragment_payload = []
        for fragment in sorted(self.fragments, key=lambda item: item.id):
            fragment_payload.append(
                {
                    "id": fragment.id,
                    "width": fragment.width,
                    "height": fragment.height,
                    "source_uri": fragment.source_uri,
                    "provenance": fragment.provenance,
                    "placement": to_jsonable(placements.get(fragment.id)),
                    "ground_truth": (
                        {
                            "x": self.truth[fragment.id][0],
                            "y": self.truth[fragment.id][1],
                        }
                        if fragment.id in self.truth
                        else None
                    ),
                }
            )
        return {
            "project_id": self.scene_id,
            "generated_at": (
                self._built_at.isoformat() if self._built_at else None
            ),
            "fragments": fragment_payload,
            "hypotheses": to_jsonable(self._hypotheses),
            "verification": to_jsonable(self.assembly.verification),
        }

    def history_payload(self) -> dict[str, Any]:
        current = self.store.get(self.scene_id)
        report = self.store.verify_history(self.scene_id)
        return {
            "current_revision": current.revision,
            "current_hash": scene_hash(current),
            "replay_verified": report.valid,
            "deltas": to_jsonable(self.store.history(self.scene_id)),
        }

