"""Application and verification of immutable GeoWeave scene deltas."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import math
from typing import Any, Mapping, Sequence

from .models import (
    DeltaOperation,
    Feature,
    MapDelta,
    MapSceneSpec,
    Transform,
    VerificationReport,
    canonical_hash,
)


class DeltaError(ValueError):
    """Base class for failures while validating or applying a delta."""


class RevisionConflictError(DeltaError):
    """The scene is not at the revision expected by the delta."""


class HashConflictError(DeltaError):
    """A supplied optimistic-lock hash does not match computed scene content."""


class FeatureConflictError(DeltaError):
    """An operation references an absent or incompatible feature."""


class InvalidOperationError(DeltaError):
    """An operation value cannot be interpreted safely."""


def scene_hash(scene: MapSceneSpec) -> str:
    """Return the canonical SHA-256 content hash of a scene."""

    if not isinstance(scene, MapSceneSpec):
        raise TypeError("scene must be a MapSceneSpec")
    return canonical_hash(scene)


def _feature_from_value(feature_id: str, value: Any) -> Feature:
    if isinstance(value, Feature):
        if value.id != feature_id:
            raise InvalidOperationError(
                f"upsert feature id {value.id!r} does not match {feature_id!r}"
            )
        return Feature(
            id=value.id,
            geometry=value.geometry,
            properties=value.properties,
            style=value.style,
        )
    if not isinstance(value, Mapping):
        raise InvalidOperationError("upsert value must be a Feature or mapping")
    value_id = value.get("id", feature_id)
    if value_id != feature_id:
        raise InvalidOperationError(
            f"upsert feature id {value_id!r} does not match {feature_id!r}"
        )
    geometry = value.get("geometry")
    if not isinstance(geometry, Mapping):
        raise InvalidOperationError("upsert value must contain a geometry mapping")
    properties = value.get("properties", {})
    style = value.get("style", {})
    if not isinstance(properties, Mapping) or not isinstance(style, Mapping):
        raise InvalidOperationError("feature properties and style must be mappings")
    return Feature(
        id=feature_id,
        geometry=dict(geometry),
        properties=dict(properties),
        style=dict(style),
    )


def _transform_from_value(value: Any) -> Transform | None:
    if isinstance(value, Transform):
        return value
    if not isinstance(value, Mapping):
        return None
    candidate: Any = value.get("transform", value)
    if isinstance(candidate, Transform):
        return candidate
    if not isinstance(candidate, Mapping):
        return None
    allowed = {"dx", "dy", "rotation_deg", "scale"}
    if not {"dx", "dy"}.issubset(candidate) or not set(candidate).issubset(allowed):
        return None
    try:
        return Transform(
            dx=candidate["dx"],
            dy=candidate["dy"],
            rotation_deg=candidate.get("rotation_deg", 0.0),
            scale=candidate.get("scale", 1.0),
        )
    except (TypeError, ValueError) as exc:
        raise InvalidOperationError(f"invalid move transform: {exc}") from exc


def _transform_position(position: Sequence[Any], transform: Transform) -> list[Any]:
    if len(position) < 2:
        raise InvalidOperationError("a coordinate position must contain x and y")
    x, y = position[0], position[1]
    if (
        isinstance(x, bool)
        or isinstance(y, bool)
        or not isinstance(x, (int, float))
        or not isinstance(y, (int, float))
        or not math.isfinite(float(x))
        or not math.isfinite(float(y))
    ):
        raise InvalidOperationError("coordinate x and y values must be finite numbers")
    angle = math.radians(transform.rotation_deg)
    scaled_x = float(x) * transform.scale
    scaled_y = float(y) * transform.scale
    moved_x = scaled_x * math.cos(angle) - scaled_y * math.sin(angle) + transform.dx
    moved_y = scaled_x * math.sin(angle) + scaled_y * math.cos(angle) + transform.dy
    return [moved_x, moved_y, *deepcopy(list(position[2:]))]


def _transform_coordinates(coordinates: Any, transform: Transform) -> Any:
    if not isinstance(coordinates, (list, tuple)):
        raise InvalidOperationError("geometry coordinates must be arrays")
    if coordinates and isinstance(coordinates[0], (int, float)) and not isinstance(
        coordinates[0], bool
    ):
        return _transform_position(coordinates, transform)
    return [_transform_coordinates(item, transform) for item in coordinates]


def transform_geometry(
    geometry: Mapping[str, Any], transform: Transform
) -> dict[str, Any]:
    """Apply an origin-centred 2D affine transform to GeoJSON-like geometry.

    Z and further coordinate components are preserved.  ``GeometryCollection``
    members are transformed recursively.
    """

    if not isinstance(geometry, Mapping):
        raise InvalidOperationError("geometry must be a mapping")
    result = deepcopy(dict(geometry))
    geometry_type = result.get("type")
    if geometry_type == "GeometryCollection":
        geometries = result.get("geometries")
        if not isinstance(geometries, list):
            raise InvalidOperationError(
                "GeometryCollection must contain a geometries array"
            )
        result["geometries"] = [
            transform_geometry(item, transform)
            for item in geometries
            if isinstance(item, Mapping)
        ]
        if len(result["geometries"]) != len(geometries):
            raise InvalidOperationError(
                "GeometryCollection members must be geometry mappings"
            )
        return result
    if "coordinates" not in result:
        raise InvalidOperationError("geometry must contain coordinates")
    result["coordinates"] = _transform_coordinates(result["coordinates"], transform)
    return result


def _move_geometry(current: Mapping[str, Any], value: Any) -> dict[str, Any]:
    transform = _transform_from_value(value)
    if transform is not None:
        return transform_geometry(current, transform)
    if not isinstance(value, Mapping):
        raise InvalidOperationError("move value must specify a transform or geometry")
    candidate = value.get("geometry", value)
    if not isinstance(candidate, Mapping):
        raise InvalidOperationError("move geometry must be a mapping")
    if not isinstance(candidate.get("type"), str):
        raise InvalidOperationError("move geometry must contain a type")
    return deepcopy(dict(candidate))


def _merge_patch(target: Mapping[str, Any], patch: Mapping[str, Any]) -> dict[str, Any]:
    """Apply RFC 7396-like merge-patch semantics to a style mapping."""

    result = deepcopy(dict(target))
    for key, value in patch.items():
        if not isinstance(key, str):
            raise InvalidOperationError("style keys must be strings")
        if value is None:
            result.pop(key, None)
        elif isinstance(value, Mapping) and isinstance(result.get(key), Mapping):
            result[key] = _merge_patch(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def _apply_operation(
    features: dict[str, Feature], operation: DeltaOperation
) -> None:
    feature_id = operation.feature_id
    if operation.op == "upsert":
        features[feature_id] = _feature_from_value(feature_id, operation.value)
        return
    if operation.op == "delete":
        if feature_id not in features:
            raise FeatureConflictError(
                f"cannot delete missing feature {feature_id!r}"
            )
        del features[feature_id]
        return
    if feature_id not in features:
        raise FeatureConflictError(
            f"cannot {operation.op} missing feature {feature_id!r}"
        )
    current = features[feature_id]
    if operation.op == "move":
        features[feature_id] = replace(
            current, geometry=_move_geometry(current.geometry, operation.value)
        )
        return
    if operation.op == "style":
        if not isinstance(operation.value, Mapping):
            raise InvalidOperationError("style value must be a mapping")
        features[feature_id] = replace(
            current, style=_merge_patch(current.style, operation.value)
        )
        return
    raise InvalidOperationError(f"unsupported operation {operation.op!r}")


def apply_delta(
    scene: MapSceneSpec,
    delta: MapDelta,
    *,
    verify_hashes: bool = True,
) -> MapSceneSpec:
    """Apply *delta* atomically and return a new scene snapshot.

    The input scene is never mutated.  Revision and optional base/new hashes are
    optimistic-lock preconditions; a failed operation produces no partial result.
    """

    if not isinstance(scene, MapSceneSpec):
        raise TypeError("scene must be a MapSceneSpec")
    if not isinstance(delta, MapDelta):
        raise TypeError("delta must be a MapDelta")
    if scene.revision != delta.base_revision:
        raise RevisionConflictError(
            f"scene revision {scene.revision} does not match delta base revision "
            f"{delta.base_revision}"
        )
    computed_base_hash = scene_hash(scene)
    if verify_hashes and delta.base_hash is not None:
        if computed_base_hash != delta.base_hash:
            raise HashConflictError(
                f"scene hash {computed_base_hash} does not match delta base hash "
                f"{delta.base_hash}"
            )

    features = dict(scene.features)
    for operation in delta.operations:
        _apply_operation(features, operation)

    result = MapSceneSpec(
        scene_id=scene.scene_id,
        crs=scene.crs,
        revision=delta.new_revision,
        features=features,
        assets=scene.assets,
    )
    computed_new_hash = scene_hash(result)
    if verify_hashes and delta.new_hash is not None:
        if computed_new_hash != delta.new_hash:
            raise HashConflictError(
                f"result hash {computed_new_hash} does not match delta new hash "
                f"{delta.new_hash}"
            )
    return result


def verify_delta(scene: MapSceneSpec, delta: MapDelta) -> VerificationReport:
    """Validate a delta without raising and return a serialisable report."""

    base_hash = scene_hash(scene)
    try:
        result = apply_delta(scene, delta)
    except (DeltaError, TypeError, ValueError) as exc:
        return VerificationReport(
            valid=False,
            errors=(str(exc),),
            scene_id=scene.scene_id,
            base_revision=scene.revision,
            new_revision=delta.new_revision,
            base_hash=base_hash,
        )
    return VerificationReport(
        valid=True,
        scene_id=scene.scene_id,
        base_revision=scene.revision,
        new_revision=result.revision,
        base_hash=base_hash,
        new_hash=scene_hash(result),
    )


__all__ = [
    "DeltaError",
    "FeatureConflictError",
    "HashConflictError",
    "InvalidOperationError",
    "RevisionConflictError",
    "apply_delta",
    "scene_hash",
    "transform_geometry",
    "verify_delta",
]
