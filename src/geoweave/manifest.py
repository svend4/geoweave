"""Load explicit fragment manifests for non-demo assemblies."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from .models import BoundarySignature, MapFragment, ModelValidationError


def fragments_from_data(
    payload: Mapping[str, Any],
) -> tuple[str, str, list[MapFragment]]:
    try:
        scene_id = str(payload["scene_id"])
        crs = str(payload["crs"])
        raw_fragments = payload["fragments"]
    except KeyError as exc:
        raise ModelValidationError(f"manifest is missing {exc.args[0]!r}") from exc
    if not isinstance(raw_fragments, list) or not raw_fragments:
        raise ModelValidationError("manifest fragments must be a non-empty array")

    fragments: list[MapFragment] = []
    for raw_fragment in raw_fragments:
        if not isinstance(raw_fragment, Mapping):
            raise ModelValidationError("each fragment must be an object")
        fragment_id = raw_fragment.get("id")
        raw_boundaries = raw_fragment.get("boundaries")
        if not isinstance(raw_boundaries, list):
            raise ModelValidationError(
                f"fragment {fragment_id!r} boundaries must be an array"
            )
        boundaries = tuple(
            BoundarySignature(
                fragment_id=str(fragment_id),
                edge_id=boundary["edge_id"],
                side=boundary["side"],
                profile=tuple(boundary["profile"]),
                labels=tuple(boundary.get("labels", ())),
                confidence=boundary.get("confidence", 1.0),
            )
            for boundary in raw_boundaries
            if isinstance(boundary, Mapping)
        )
        if len(boundaries) != len(raw_boundaries):
            raise ModelValidationError(
                f"fragment {fragment_id!r} has a non-object boundary"
            )
        fragments.append(
            MapFragment(
                id=str(fragment_id),
                crs=str(raw_fragment.get("crs", crs)),
                width=raw_fragment["width"],
                height=raw_fragment["height"],
                source_uri=raw_fragment["source_uri"],
                provenance=dict(raw_fragment.get("provenance", {})),
                boundaries=boundaries,
            )
        )
    return scene_id, crs, fragments


def load_fragment_manifest(
    path: str | Path,
) -> tuple[str, str, list[MapFragment]]:
    manifest_path = Path(path)
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ModelValidationError(
            f"invalid JSON in {manifest_path}: {exc}"
        ) from exc
    if not isinstance(payload, Mapping):
        raise ModelValidationError("manifest root must be an object")
    return fragments_from_data(payload)


__all__ = ["fragments_from_data", "load_fragment_manifest"]

