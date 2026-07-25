"""Thread-safe in-memory scene store with idempotent delta application."""

from __future__ import annotations

from copy import deepcopy
from threading import RLock
from typing import Iterable

from .delta import DeltaError, apply_delta as apply_scene_delta, scene_hash
from .models import (
    Feature,
    MapDelta,
    MapSceneSpec,
    VerificationReport,
    canonical_hash,
)


class SceneStoreError(RuntimeError):
    """Base class for scene-store failures."""


class SceneNotFoundError(SceneStoreError, KeyError):
    """The requested scene has not been registered."""


class SceneConflictError(SceneStoreError):
    """A scene id or delta id was reused with different content."""


class RevisionNotFoundError(SceneStoreError):
    """Replay was requested at a revision absent from the scene history."""


def _clone_feature(feature: Feature) -> Feature:
    return Feature(
        id=feature.id,
        geometry=feature.geometry,
        properties=feature.properties,
        style=feature.style,
    )


def _clone_scene(scene: MapSceneSpec) -> MapSceneSpec:
    return MapSceneSpec(
        scene_id=scene.scene_id,
        crs=scene.crs,
        revision=scene.revision,
        features={
            feature_id: _clone_feature(feature)
            for feature_id, feature in scene.features.items()
        },
        assets=scene.assets,
    )


class SceneStore:
    """Keep scene snapshots and their append-only delta history.

    ``delta_id`` is a global idempotency key within a store.  Retrying exactly
    the same delta is a no-op and returns the current scene.  Reusing that id for
    different content or another scene raises :class:`SceneConflictError`.
    """

    def __init__(self, scenes: Iterable[MapSceneSpec] = ()) -> None:
        self._lock = RLock()
        self._initial: dict[str, MapSceneSpec] = {}
        self._current: dict[str, MapSceneSpec] = {}
        self._history: dict[str, list[MapDelta]] = {}
        self._delta_ids: dict[str, tuple[str, str]] = {}
        for scene in scenes:
            self.register(scene)

    def __len__(self) -> int:
        with self._lock:
            return len(self._current)

    def __contains__(self, scene_id: object) -> bool:
        with self._lock:
            return isinstance(scene_id, str) and scene_id in self._current

    def register(self, scene: MapSceneSpec) -> MapSceneSpec:
        """Register an initial snapshot, idempotently by id and content."""

        if not isinstance(scene, MapSceneSpec):
            raise TypeError("scene must be a MapSceneSpec")
        candidate = _clone_scene(scene)
        with self._lock:
            existing = self._current.get(scene.scene_id)
            if existing is not None:
                if scene_hash(existing) != scene_hash(candidate):
                    raise SceneConflictError(
                        f"scene id {scene.scene_id!r} is already registered "
                        "with different content"
                    )
                return _clone_scene(existing)
            self._initial[scene.scene_id] = _clone_scene(candidate)
            self._current[scene.scene_id] = candidate
            self._history[scene.scene_id] = []
            return _clone_scene(candidate)

    create_scene = register
    add_scene = register

    def get(self, scene_id: str) -> MapSceneSpec:
        """Return a detached copy of the current scene snapshot."""

        with self._lock:
            try:
                scene = self._current[scene_id]
            except KeyError as exc:
                raise SceneNotFoundError(scene_id) from exc
            return _clone_scene(scene)

    snapshot = get

    def list_scene_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._current))

    def contains_delta(self, delta_id: str) -> bool:
        with self._lock:
            return delta_id in self._delta_ids

    def apply_delta(self, scene_id: str, delta: MapDelta) -> MapSceneSpec:
        """Apply a delta atomically, with global ``delta_id`` idempotency."""

        if not isinstance(delta, MapDelta):
            raise TypeError("delta must be a MapDelta")
        fingerprint = canonical_hash(delta)
        with self._lock:
            if scene_id not in self._current:
                raise SceneNotFoundError(scene_id)
            prior = self._delta_ids.get(delta.delta_id)
            if prior is not None:
                prior_scene_id, prior_fingerprint = prior
                if prior_scene_id != scene_id or prior_fingerprint != fingerprint:
                    raise SceneConflictError(
                        f"delta id {delta.delta_id!r} was already used with "
                        "different content or for another scene"
                    )
                return _clone_scene(self._current[scene_id])

            result = apply_scene_delta(self._current[scene_id], delta)
            stored_delta = deepcopy(delta)
            stored_result = _clone_scene(result)
            self._history[scene_id].append(stored_delta)
            self._current[scene_id] = stored_result
            self._delta_ids[delta.delta_id] = (scene_id, fingerprint)
            return _clone_scene(stored_result)

    apply = apply_delta

    def history(
        self,
        scene_id: str,
        *,
        after_revision: int | None = None,
        through_revision: int | None = None,
    ) -> tuple[MapDelta, ...]:
        """Return detached history, optionally bounded by resulting revisions."""

        with self._lock:
            if scene_id not in self._current:
                raise SceneNotFoundError(scene_id)
            items = self._history[scene_id]
            selected = (
                item
                for item in items
                if (after_revision is None or item.new_revision > after_revision)
                and (
                    through_revision is None
                    or item.new_revision <= through_revision
                )
            )
            return tuple(deepcopy(item) for item in selected)

    def replay(
        self,
        scene_id: str,
        *,
        through_revision: int | None = None,
        verify_hashes: bool = True,
    ) -> MapSceneSpec:
        """Reconstruct a scene from its initial snapshot and ordered history."""

        with self._lock:
            if scene_id not in self._current:
                raise SceneNotFoundError(scene_id)
            initial = _clone_scene(self._initial[scene_id])
            deltas = tuple(deepcopy(self._history[scene_id]))
            latest = self._current[scene_id]

        if through_revision is not None:
            if isinstance(through_revision, bool) or not isinstance(
                through_revision, int
            ):
                raise TypeError("through_revision must be an integer")
            if through_revision < initial.revision:
                raise RevisionNotFoundError(
                    f"revision {through_revision} predates initial revision "
                    f"{initial.revision}"
                )

        result = initial
        for delta in deltas:
            if (
                through_revision is not None
                and delta.new_revision > through_revision
            ):
                break
            result = apply_scene_delta(
                result, delta, verify_hashes=verify_hashes
            )

        expected_revision = (
            latest.revision if through_revision is None else through_revision
        )
        if result.revision != expected_revision:
            raise RevisionNotFoundError(
                f"revision {expected_revision} is not present in scene "
                f"{scene_id!r} history"
            )
        if through_revision is None and scene_hash(result) != scene_hash(latest):
            raise SceneConflictError(
                f"replayed scene {scene_id!r} does not match its current snapshot"
            )
        return _clone_scene(result)

    def verify_history(self, scene_id: str) -> VerificationReport:
        """Check that a complete replay reproduces the stored current snapshot."""

        with self._lock:
            if scene_id not in self._current:
                raise SceneNotFoundError(scene_id)
            initial = self._initial[scene_id]
            current = self._current[scene_id]
            base_revision = initial.revision
            new_revision = current.revision
            base_hash = scene_hash(initial)
            expected_hash = scene_hash(current)
        try:
            replayed = self.replay(scene_id)
        except (DeltaError, SceneStoreError, TypeError, ValueError) as exc:
            return VerificationReport(
                valid=False,
                errors=(str(exc),),
                scene_id=scene_id,
                base_revision=base_revision,
                new_revision=new_revision,
                base_hash=base_hash,
            )
        replayed_hash = scene_hash(replayed)
        if replayed_hash != expected_hash:
            return VerificationReport(
                valid=False,
                errors=("replayed scene hash differs from current scene hash",),
                scene_id=scene_id,
                base_revision=base_revision,
                new_revision=new_revision,
                base_hash=base_hash,
                new_hash=replayed_hash,
            )
        return VerificationReport(
            valid=True,
            scene_id=scene_id,
            base_revision=base_revision,
            new_revision=new_revision,
            base_hash=base_hash,
            new_hash=replayed_hash,
        )


__all__ = [
    "RevisionNotFoundError",
    "SceneConflictError",
    "SceneNotFoundError",
    "SceneStore",
    "SceneStoreError",
]
