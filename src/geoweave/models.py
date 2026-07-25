"""Core, dependency-free domain models for GeoWeave.

The models deliberately keep geometry and auxiliary metadata as JSON-compatible
dictionaries.  GeoWeave is concerned with identity, provenance, deltas, and
reproducibility; a dedicated geometry library can be layered on top when
topological validation or spatial indexing is required.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field, fields, is_dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Literal, Mapping, TypeAlias


JSONScalar: TypeAlias = None | bool | int | float | str
JSONValue: TypeAlias = JSONScalar | list["JSONValue"] | dict[str, "JSONValue"]
EdgeKey: TypeAlias = tuple[str, str]
DeltaOp: TypeAlias = Literal["upsert", "delete", "move", "style"]


class ModelValidationError(ValueError):
    """Raised when a domain model violates an invariant."""


def _require_text(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ModelValidationError(f"{name} must be a non-empty string")


def _require_id(value: str, name: str = "id") -> None:
    _require_text(value, name)


def _require_finite(value: int | float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ModelValidationError(f"{name} must be a finite number")
    if not math.isfinite(float(value)):
        raise ModelValidationError(f"{name} must be a finite number")


def _require_confidence(value: int | float, name: str = "confidence") -> None:
    _require_finite(value, name)
    if not 0.0 <= float(value) <= 1.0:
        raise ModelValidationError(f"{name} must be between 0 and 1")


def _copy_json_mapping(value: Mapping[str, Any], name: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ModelValidationError(f"{name} must be a mapping")
    copied = deepcopy(dict(value))
    canonical_json(copied)
    return copied


def _normalise_datetime(value: datetime | str, name: str) -> datetime:
    if isinstance(value, str):
        candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            value = datetime.fromisoformat(candidate)
        except ValueError as exc:
            raise ModelValidationError(f"{name} must be an ISO-8601 datetime") from exc
    if not isinstance(value, datetime):
        raise ModelValidationError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ModelValidationError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _normalise_hash(value: str | None, name: str) -> str | None:
    if value is None:
        return None
    _require_text(value, name)
    normalised = value.lower()
    if len(normalised) != 64 or any(char not in "0123456789abcdef" for char in normalised):
        raise ModelValidationError(f"{name} must be a 64-character SHA-256 hex digest")
    return normalised


def edge_key(fragment_id: str, edge_id: str) -> EdgeKey:
    """Return the globally unambiguous key for a fragment boundary."""

    _require_id(fragment_id, "fragment_id")
    _require_id(edge_id, "edge_id")
    return fragment_id, edge_id


def _canonical_value(value: Any) -> JSONValue:
    """Convert supported values into a deterministic JSON-compatible tree."""

    if is_dataclass(value) and not isinstance(value, type):
        return {
            item.name: _canonical_value(getattr(value, item.name))
            for item in fields(value)
        }
    if isinstance(value, datetime):
        normalised = _normalise_datetime(value, "datetime")
        return normalised.isoformat(timespec="microseconds").replace("+00:00", "Z")
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        converted: dict[str, JSONValue] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("canonical mappings require string keys")
            converted[key] = _canonical_value(item)
        return converted
    if isinstance(value, (tuple, list)):
        return [_canonical_value(item) for item in value]
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("non-finite floats are not canonical JSON values")
        return 0.0 if value == 0.0 else value
    raise TypeError(f"{type(value).__name__} is not canonical JSON-compatible")


def canonical_data(value: Any) -> JSONValue:
    """Return a detached, JSON-compatible canonical representation."""

    return _canonical_value(value)


def canonical_json(value: Any) -> str:
    """Serialise *value* deterministically with no insignificant whitespace."""

    return json.dumps(
        _canonical_value(value),
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def canonical_bytes(value: Any) -> bytes:
    """Return UTF-8 encoded :func:`canonical_json`."""

    return canonical_json(value).encode("utf-8")


def canonical_hash(value: Any) -> str:
    """Return a SHA-256 digest of the canonical serialisation."""

    return hashlib.sha256(canonical_bytes(value)).hexdigest()


@dataclass(frozen=True, slots=True)
class BoundarySignature:
    fragment_id: str
    edge_id: str
    side: str
    profile: tuple[float, ...]
    labels: tuple[str, ...]
    confidence: float

    def __post_init__(self) -> None:
        _require_id(self.fragment_id, "fragment_id")
        _require_id(self.edge_id, "edge_id")
        _require_text(self.side, "side")
        profile = tuple(float(item) for item in self.profile)
        for index, item in enumerate(profile):
            _require_finite(item, f"profile[{index}]")
        labels = tuple(self.labels)
        for index, label in enumerate(labels):
            _require_text(label, f"labels[{index}]")
        _require_confidence(self.confidence)
        object.__setattr__(self, "profile", profile)
        object.__setattr__(self, "labels", labels)
        object.__setattr__(self, "confidence", float(self.confidence))

    @property
    def key(self) -> EdgeKey:
        return edge_key(self.fragment_id, self.edge_id)


@dataclass(frozen=True, slots=True)
class MapFragment:
    id: str
    crs: str
    width: float
    height: float
    source_uri: str
    provenance: dict[str, Any]
    boundaries: tuple[BoundarySignature, ...]

    def __post_init__(self) -> None:
        _require_id(self.id)
        _require_text(self.crs, "crs")
        _require_finite(self.width, "width")
        _require_finite(self.height, "height")
        if float(self.width) <= 0 or float(self.height) <= 0:
            raise ModelValidationError("width and height must be greater than zero")
        _require_text(self.source_uri, "source_uri")
        boundaries = tuple(self.boundaries)
        seen: set[EdgeKey] = set()
        for boundary in boundaries:
            if not isinstance(boundary, BoundarySignature):
                raise ModelValidationError(
                    "boundaries must contain BoundarySignature instances"
                )
            if boundary.fragment_id != self.id:
                raise ModelValidationError(
                    "boundary fragment_id must match the owning fragment id"
                )
            if boundary.key in seen:
                raise ModelValidationError(f"duplicate boundary key: {boundary.key!r}")
            seen.add(boundary.key)
        object.__setattr__(
            self, "provenance", _copy_json_mapping(self.provenance, "provenance")
        )
        object.__setattr__(self, "boundaries", boundaries)


@dataclass(frozen=True, slots=True)
class Transform:
    dx: float
    dy: float
    rotation_deg: float = 0.0
    scale: float = 1.0

    def __post_init__(self) -> None:
        for name in ("dx", "dy", "rotation_deg", "scale"):
            _require_finite(getattr(self, name), name)
            object.__setattr__(self, name, float(getattr(self, name)))
        if self.scale <= 0.0:
            raise ModelValidationError("scale must be greater than zero")


@dataclass(frozen=True, slots=True)
class Placement:
    fragment_id: str
    transform: Transform
    confidence: float

    def __post_init__(self) -> None:
        _require_id(self.fragment_id, "fragment_id")
        if not isinstance(self.transform, Transform):
            raise ModelValidationError("transform must be a Transform")
        _require_confidence(self.confidence)
        object.__setattr__(self, "confidence", float(self.confidence))


@dataclass(frozen=True, slots=True)
class MatchHypothesis:
    id: str
    source_fragment_id: str
    source_edge_id: str
    target_fragment_id: str
    target_edge_id: str
    transform: Transform
    component_scores: dict[str, float]
    evidence: dict[str, Any]
    confidence: float
    accepted: bool = False

    def __post_init__(self) -> None:
        _require_id(self.id)
        source_key = edge_key(self.source_fragment_id, self.source_edge_id)
        target_key = edge_key(self.target_fragment_id, self.target_edge_id)
        if source_key == target_key:
            raise ModelValidationError("a boundary cannot be matched to itself")
        if not isinstance(self.transform, Transform):
            raise ModelValidationError("transform must be a Transform")
        if not isinstance(self.component_scores, Mapping):
            raise ModelValidationError("component_scores must be a mapping")
        scores: dict[str, float] = {}
        for name, score in self.component_scores.items():
            _require_text(name, "component score name")
            _require_confidence(score, f"component_scores[{name!r}]")
            scores[name] = float(score)
        _require_confidence(self.confidence)
        if not isinstance(self.accepted, bool):
            raise ModelValidationError("accepted must be a bool")
        object.__setattr__(self, "component_scores", scores)
        object.__setattr__(
            self, "evidence", _copy_json_mapping(self.evidence, "evidence")
        )
        object.__setattr__(self, "confidence", float(self.confidence))

    @property
    def source_edge_key(self) -> EdgeKey:
        return edge_key(self.source_fragment_id, self.source_edge_id)

    @property
    def target_edge_key(self) -> EdgeKey:
        return edge_key(self.target_fragment_id, self.target_edge_id)


@dataclass(frozen=True, slots=True)
class Feature:
    id: str
    geometry: dict[str, Any]
    properties: dict[str, Any] = field(default_factory=dict)
    style: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_id(self.id)
        geometry = _copy_json_mapping(self.geometry, "geometry")
        geometry_type = geometry.get("type")
        if not isinstance(geometry_type, str) or not geometry_type.strip():
            raise ModelValidationError("geometry must contain a non-empty 'type'")
        object.__setattr__(self, "geometry", geometry)
        object.__setattr__(
            self, "properties", _copy_json_mapping(self.properties, "properties")
        )
        object.__setattr__(self, "style", _copy_json_mapping(self.style, "style"))


@dataclass(frozen=True, slots=True)
class MapSceneSpec:
    scene_id: str
    crs: str
    revision: int
    features: dict[str, Feature]
    assets: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _require_id(self.scene_id, "scene_id")
        _require_text(self.crs, "crs")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int):
            raise ModelValidationError("revision must be an integer")
        if self.revision < 0:
            raise ModelValidationError("revision must be non-negative")
        if not isinstance(self.features, Mapping):
            raise ModelValidationError("features must be a mapping")
        features_copy: dict[str, Feature] = {}
        for key, feature in self.features.items():
            _require_id(key, "feature key")
            if not isinstance(feature, Feature):
                raise ModelValidationError("features must contain Feature instances")
            if key != feature.id:
                raise ModelValidationError(
                    f"feature key {key!r} does not match Feature.id {feature.id!r}"
                )
            features_copy[key] = feature
        object.__setattr__(self, "features", features_copy)
        object.__setattr__(self, "assets", _copy_json_mapping(self.assets, "assets"))

    def to_dict(self) -> dict[str, Any]:
        return canonical_data(self)  # type: ignore[return-value]

    def content_hash(self) -> str:
        return canonical_hash(self)


@dataclass(frozen=True, slots=True)
class DeltaOperation:
    op: DeltaOp
    feature_id: str
    value: Any = None

    def __post_init__(self) -> None:
        if self.op not in {"upsert", "delete", "move", "style"}:
            raise ModelValidationError(
                "op must be one of: upsert, delete, move, style"
            )
        _require_id(self.feature_id, "feature_id")
        if self.op == "delete":
            if self.value is not None:
                raise ModelValidationError("delete operations must have value=None")
        elif self.value is None:
            raise ModelValidationError(f"{self.op} operations require a value")
        elif self.op == "upsert":
            if not isinstance(self.value, (Feature, Mapping)):
                raise ModelValidationError(
                    "upsert value must be a Feature or feature mapping"
                )
        elif self.op == "move":
            if not isinstance(self.value, (Transform, Mapping)):
                raise ModelValidationError(
                    "move value must be a Transform or mapping"
                )
        elif self.op == "style" and not isinstance(self.value, Mapping):
            raise ModelValidationError("style value must be a mapping")

        if isinstance(self.value, Mapping):
            object.__setattr__(
                self, "value", _copy_json_mapping(self.value, "operation value")
            )


@dataclass(frozen=True, slots=True)
class MapDelta:
    delta_id: str
    base_revision: int
    new_revision: int
    author: str
    operations: tuple[DeltaOperation, ...]
    created_at: datetime | str = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    base_hash: str | None = None
    new_hash: str | None = None

    def __post_init__(self) -> None:
        _require_id(self.delta_id, "delta_id")
        for name in ("base_revision", "new_revision"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ModelValidationError(f"{name} must be an integer")
            if value < 0:
                raise ModelValidationError(f"{name} must be non-negative")
        if self.new_revision <= self.base_revision:
            raise ModelValidationError("new_revision must be greater than base_revision")
        _require_text(self.author, "author")
        operations = tuple(self.operations)
        if not operations:
            raise ModelValidationError("operations must not be empty")
        if not all(isinstance(item, DeltaOperation) for item in operations):
            raise ModelValidationError(
                "operations must contain DeltaOperation instances"
            )
        object.__setattr__(self, "operations", operations)
        object.__setattr__(
            self, "created_at", _normalise_datetime(self.created_at, "created_at")
        )
        object.__setattr__(
            self, "base_hash", _normalise_hash(self.base_hash, "base_hash")
        )
        object.__setattr__(
            self, "new_hash", _normalise_hash(self.new_hash, "new_hash")
        )

    def to_dict(self) -> dict[str, Any]:
        return canonical_data(self)  # type: ignore[return-value]

    def content_hash(self) -> str:
        return canonical_hash(self)


@dataclass(frozen=True, slots=True)
class VerificationReport:
    valid: bool
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    scene_id: str | None = None
    base_revision: int | None = None
    new_revision: int | None = None
    base_hash: str | None = None
    new_hash: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.valid, bool):
            raise ModelValidationError("valid must be a bool")
        errors = tuple(self.errors)
        warnings = tuple(self.warnings)
        for index, message in enumerate(errors):
            _require_text(message, f"errors[{index}]")
        for index, message in enumerate(warnings):
            _require_text(message, f"warnings[{index}]")
        if self.scene_id is not None:
            _require_id(self.scene_id, "scene_id")
        for name in ("base_revision", "new_revision"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 0
            ):
                raise ModelValidationError(f"{name} must be a non-negative integer")
        object.__setattr__(self, "errors", errors)
        object.__setattr__(self, "warnings", warnings)
        object.__setattr__(
            self, "base_hash", _normalise_hash(self.base_hash, "base_hash")
        )
        object.__setattr__(
            self, "new_hash", _normalise_hash(self.new_hash, "new_hash")
        )

    @property
    def ok(self) -> bool:
        """Compatibility-friendly alias for :attr:`valid`."""

        return self.valid


__all__ = [
    "BoundarySignature",
    "DeltaOp",
    "DeltaOperation",
    "EdgeKey",
    "Feature",
    "JSONValue",
    "MapDelta",
    "MapFragment",
    "MapSceneSpec",
    "MatchHypothesis",
    "ModelValidationError",
    "Placement",
    "Transform",
    "VerificationReport",
    "canonical_bytes",
    "canonical_data",
    "canonical_hash",
    "canonical_json",
    "edge_key",
]
