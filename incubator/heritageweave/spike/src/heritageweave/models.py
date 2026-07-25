"""Dependency-free domain models for the bounded HeritageWeave spike.

The spike deliberately models document fragments in local pixel coordinates.
It has no GIS types and no dependency on GeoWeave.  Scores are ranking
signals, not calibrated probabilities.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import math
from typing import Any, Iterator, Literal, Mapping, TypeAlias, TypeVar


JSONScalar: TypeAlias = None | bool | int | float | str
JSONValue: TypeAlias = JSONScalar | list["JSONValue"] | dict[str, "JSONValue"]
ChannelStatus: TypeAlias = Literal["available", "unavailable"]
Matrix3: TypeAlias = tuple[
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
]

EVIDENCE_CHANNELS = ("geometry", "keypoints", "material", "ink", "text")

_T = TypeVar("_T")


class FrozenMapping(Mapping[str, _T]):
    """A recursively frozen, deepcopy-safe mapping."""

    __slots__ = ("_data",)

    def __init__(self, value: Mapping[str, _T]) -> None:
        object.__setattr__(
            self,
            "_data",
            {key: _freeze(item) for key, item in value.items()},
        )

    def __getitem__(self, key: str) -> _T:
        return self._data[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __repr__(self) -> str:
        return f"FrozenMapping({self._data!r})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Mapping) and dict(self.items()) == dict(other.items())

    def __deepcopy__(self, memo: dict[int, Any]) -> "FrozenMapping[_T]":
        memo[id(self)] = self
        return self


def _freeze(value: Any) -> Any:
    if isinstance(value, FrozenMapping):
        return value
    if isinstance(value, Mapping):
        return FrozenMapping(value)
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze(item) for item in value)
    return deepcopy(value)


class ModelValidationError(ValueError):
    """Raised when a spike model violates a domain invariant."""


def _text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ModelValidationError(f"{name} must be a non-empty string")
    return value


def _finite(value: int | float, name: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        raise ModelValidationError(f"{name} must be a finite number")
    return float(value)


def _rank_score(value: int | float, name: str = "rank_score") -> float:
    score = _finite(value, name)
    if not 0.0 <= score <= 1.0:
        raise ModelValidationError(f"{name} must be between 0 and 1")
    return score


def _mapping(value: Mapping[str, Any], name: str) -> FrozenMapping[Any]:
    if not isinstance(value, Mapping):
        raise ModelValidationError(f"{name} must be a mapping")
    return FrozenMapping(value)


def identity_matrix() -> Matrix3:
    """Return a row-major 3x3 identity homography."""

    return (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)


@dataclass(frozen=True, slots=True, order=True)
class Point2D:
    x: float
    y: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "x", _finite(self.x, "x"))
        object.__setattr__(self, "y", _finite(self.y, "y"))


@dataclass(frozen=True, slots=True)
class EvidenceChannel:
    """One independently reported evidence channel.

    ``rank_score`` is optional for an available observation and mandatory only
    after that channel has been compared.  An unavailable channel never
    silently contributes zero to a combined score.
    """

    status: ChannelStatus
    rank_score: float | None = None
    details: Mapping[str, Any] = field(default_factory=dict)
    reason: str | None = None

    def __post_init__(self) -> None:
        if self.status not in {"available", "unavailable"}:
            raise ModelValidationError(
                "status must be 'available' or 'unavailable'"
            )
        if self.rank_score is not None:
            object.__setattr__(
                self, "rank_score", _rank_score(self.rank_score)
            )
        if self.status == "unavailable":
            if self.rank_score is not None:
                raise ModelValidationError(
                    "unavailable channels cannot have a rank_score"
                )
            _text(self.reason or "", "reason")
        object.__setattr__(
            self, "details", _mapping(self.details, "details")
        )


def unavailable_channel(reason: str) -> EvidenceChannel:
    """Construct an explicit unavailable evidence channel."""

    return EvidenceChannel(status="unavailable", reason=reason)


@dataclass(frozen=True, slots=True)
class Keypoint:
    id: str
    point: Point2D
    descriptor: tuple[float, ...]
    interface_id: str | None = None

    def __post_init__(self) -> None:
        _text(self.id, "id")
        if not isinstance(self.point, Point2D):
            raise ModelValidationError("point must be a Point2D")
        descriptor = tuple(
            _finite(item, f"descriptor[{index}]")
            for index, item in enumerate(self.descriptor)
        )
        if len(descriptor) < 4:
            raise ModelValidationError(
                "descriptor must contain at least four values"
            )
        object.__setattr__(self, "descriptor", descriptor)
        if self.interface_id is not None:
            _text(self.interface_id, "interface_id")


@dataclass(frozen=True, slots=True)
class InterfaceObservation:
    """One ordered, factual contour interface on a fragment."""

    id: str
    name: str
    contour: tuple[Point2D, ...]
    keypoint_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _text(self.id, "id")
        _text(self.name, "name")
        contour = tuple(self.contour)
        if len(contour) < 2 or not all(
            isinstance(point, Point2D) for point in contour
        ):
            raise ModelValidationError(
                "interface contour must contain at least two Point2D values"
            )
        keypoint_ids = tuple(self.keypoint_ids)
        if len(keypoint_ids) != len(set(keypoint_ids)):
            raise ModelValidationError(
                "interface keypoint IDs must be unique"
            )
        for keypoint_id in keypoint_ids:
            _text(keypoint_id, "keypoint_id")
        object.__setattr__(self, "contour", contour)
        object.__setattr__(self, "keypoint_ids", keypoint_ids)


@dataclass(frozen=True, slots=True)
class Fragment:
    """An immutable observation of one physical document fragment."""

    id: str
    width: float
    height: float
    source_uri: str
    contour: tuple[Point2D, ...]
    keypoints: tuple[Keypoint, ...]
    interfaces: tuple[InterfaceObservation, ...]
    channels: Mapping[str, EvidenceChannel]
    provenance: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _text(self.id, "id")
        width = _finite(self.width, "width")
        height = _finite(self.height, "height")
        if width <= 0.0 or height <= 0.0:
            raise ModelValidationError("width and height must be positive")
        _text(self.source_uri, "source_uri")
        contour = tuple(self.contour)
        if len(contour) < 4 or not all(
            isinstance(point, Point2D) for point in contour
        ):
            raise ModelValidationError(
                "contour must contain at least four Point2D values"
            )
        if len(set(contour)) < 3:
            raise ModelValidationError(
                "contour must contain at least three distinct points"
            )
        keypoints = tuple(self.keypoints)
        if not all(isinstance(item, Keypoint) for item in keypoints):
            raise ModelValidationError(
                "keypoints must contain Keypoint values"
            )
        keypoint_ids = [item.id for item in keypoints]
        if len(keypoint_ids) != len(set(keypoint_ids)):
            raise ModelValidationError("keypoint IDs must be unique per fragment")
        interfaces = tuple(self.interfaces)
        if not interfaces or not all(
            isinstance(item, InterfaceObservation) for item in interfaces
        ):
            raise ModelValidationError(
                "a fragment must contain at least one InterfaceObservation"
            )
        interface_ids = [item.id for item in interfaces]
        if len(interface_ids) != len(set(interface_ids)):
            raise ModelValidationError("interface IDs must be unique")
        known_keypoints = set(keypoint_ids)
        for interface in interfaces:
            unknown = sorted(set(interface.keypoint_ids) - known_keypoints)
            if unknown:
                raise ModelValidationError(
                    f"interface {interface.id!r} references unknown keypoints: "
                    f"{unknown!r}"
                )
        keyed_interfaces = {
            keypoint.interface_id
            for keypoint in keypoints
            if keypoint.interface_id is not None
        }
        if not keyed_interfaces.issubset(set(interface_ids)):
            raise ModelValidationError(
                "keypoint references an unknown interface"
            )
        if not isinstance(self.channels, Mapping):
            raise ModelValidationError("channels must be a mapping")
        channels = dict(self.channels)
        missing = sorted(set(EVIDENCE_CHANNELS) - set(channels))
        if missing:
            raise ModelValidationError(
                f"missing evidence channels: {missing!r}"
            )
        if not all(
            isinstance(channel, EvidenceChannel)
            for channel in channels.values()
        ):
            raise ModelValidationError(
                "channels must contain EvidenceChannel values"
            )
        object.__setattr__(self, "width", width)
        object.__setattr__(self, "height", height)
        object.__setattr__(self, "contour", contour)
        object.__setattr__(self, "keypoints", keypoints)
        object.__setattr__(self, "interfaces", interfaces)
        object.__setattr__(self, "channels", _mapping(channels, "channels"))
        object.__setattr__(
            self, "provenance", _mapping(self.provenance, "provenance")
        )


@dataclass(frozen=True, slots=True)
class Correspondence:
    id: str
    source_keypoint_id: str
    target_keypoint_id: str
    source_point: Point2D
    target_point: Point2D
    descriptor_distance: float

    def __post_init__(self) -> None:
        for name in ("id", "source_keypoint_id", "target_keypoint_id"):
            _text(getattr(self, name), name)
        if not isinstance(self.source_point, Point2D) or not isinstance(
            self.target_point, Point2D
        ):
            raise ModelValidationError(
                "source_point and target_point must be Point2D values"
            )
        distance = _finite(
            self.descriptor_distance, "descriptor_distance"
        )
        if distance < 0.0:
            raise ModelValidationError(
                "descriptor_distance must be non-negative"
            )
        object.__setattr__(self, "descriptor_distance", distance)


@dataclass(frozen=True, slots=True)
class Homography:
    """A local-to-local or local-to-document projective transform."""

    matrix: Matrix3
    inlier_ids: tuple[str, ...] = ()
    evaluation_ids: tuple[str, ...] = ()
    residuals: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        matrix = tuple(
            _finite(item, f"matrix[{index}]")
            for index, item in enumerate(self.matrix)
        )
        if len(matrix) != 9:
            raise ModelValidationError("matrix must contain nine values")
        determinant = (
            matrix[0] * (matrix[4] * matrix[8] - matrix[5] * matrix[7])
            - matrix[1] * (matrix[3] * matrix[8] - matrix[5] * matrix[6])
            + matrix[2] * (matrix[3] * matrix[7] - matrix[4] * matrix[6])
        )
        if abs(determinant) <= 1e-12:
            raise ModelValidationError("homography matrix must be invertible")
        inlier_ids = tuple(self.inlier_ids)
        if len(inlier_ids) != len(set(inlier_ids)):
            raise ModelValidationError("inlier IDs must be unique")
        evaluation_ids = tuple(self.evaluation_ids)
        if len(evaluation_ids) != len(set(evaluation_ids)):
            raise ModelValidationError("evaluation IDs must be unique")
        if set(inlier_ids) & set(evaluation_ids):
            raise ModelValidationError(
                "fit inlier IDs and held-out evaluation IDs must be disjoint"
            )
        residuals = {
            str(key): _finite(value, f"residuals[{key!r}]")
            for key, value in self.residuals.items()
        }
        if any(value < 0.0 for value in residuals.values()):
            raise ModelValidationError("residuals must be non-negative")
        if not (set(inlier_ids) | set(evaluation_ids)).issubset(residuals):
            raise ModelValidationError(
                "every fit inlier and held-out evaluation must have a residual"
            )
        object.__setattr__(self, "matrix", matrix)
        object.__setattr__(self, "inlier_ids", inlier_ids)
        object.__setattr__(self, "evaluation_ids", evaluation_ids)
        object.__setattr__(self, "residuals", _mapping(residuals, "residuals"))

    @classmethod
    def identity(cls) -> "Homography":
        return cls(identity_matrix())


@dataclass(frozen=True, slots=True)
class JoinHypothesis:
    id: str
    source_fragment_id: str
    target_fragment_id: str
    source_interface_id: str
    target_interface_id: str
    homography: Homography
    correspondences: tuple[Correspondence, ...]
    channels: Mapping[str, EvidenceChannel]
    rank_score: float
    evidence: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in (
            "id",
            "source_fragment_id",
            "target_fragment_id",
            "source_interface_id",
            "target_interface_id",
        ):
            _text(getattr(self, name), name)
        if self.source_fragment_id == self.target_fragment_id:
            raise ModelValidationError(
                "a join must connect different fragments"
            )
        if not isinstance(self.homography, Homography):
            raise ModelValidationError("homography must be a Homography")
        correspondences = tuple(self.correspondences)
        if len(correspondences) < 4 or not all(
            isinstance(item, Correspondence) for item in correspondences
        ):
            raise ModelValidationError(
                "a join requires at least four correspondences"
            )
        channels = dict(self.channels)
        missing = sorted(set(EVIDENCE_CHANNELS) - set(channels))
        if missing:
            raise ModelValidationError(
                f"missing evidence channels: {missing!r}"
            )
        if not all(
            isinstance(channel, EvidenceChannel)
            for channel in channels.values()
        ):
            raise ModelValidationError(
                "channels must contain EvidenceChannel values"
            )
        object.__setattr__(self, "correspondences", correspondences)
        object.__setattr__(self, "channels", _mapping(channels, "channels"))
        object.__setattr__(
            self, "rank_score", _rank_score(self.rank_score)
        )
        object.__setattr__(
            self, "evidence", _mapping(self.evidence, "evidence")
        )

    @property
    def fragment_pair(self) -> tuple[str, str]:
        return tuple(
            sorted((self.source_fragment_id, self.target_fragment_id))
        )  # type: ignore[return-value]


@dataclass(frozen=True, slots=True)
class Placement:
    fragment_id: str
    homography: Homography

    def __post_init__(self) -> None:
        _text(self.fragment_id, "fragment_id")
        if not isinstance(self.homography, Homography):
            raise ModelValidationError("homography must be a Homography")


@dataclass(frozen=True, slots=True)
class ReconstructionBranch:
    id: str
    placements: Mapping[str, Placement]
    join_ids: tuple[str, ...]
    rank_score: float
    diagnostics: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _text(self.id, "id")
        placements = dict(self.placements)
        for key, placement in placements.items():
            _text(key, "placement key")
            if not isinstance(placement, Placement):
                raise ModelValidationError(
                    "placements must contain Placement values"
                )
            if placement.fragment_id != key:
                raise ModelValidationError(
                    "placement key must match placement.fragment_id"
                )
        join_ids = tuple(self.join_ids)
        if len(join_ids) != len(set(join_ids)):
            raise ModelValidationError("branch join IDs must be unique")
        object.__setattr__(self, "placements", _mapping(placements, "placements"))
        object.__setattr__(self, "join_ids", join_ids)
        object.__setattr__(
            self, "rank_score", _rank_score(self.rank_score)
        )
        object.__setattr__(
            self, "diagnostics",
            _mapping(self.diagnostics, "diagnostics"),
        )


@dataclass(frozen=True, slots=True)
class GroundTruth:
    placements: Mapping[str, Placement]
    adjacencies: frozenset[tuple[str, str]]
    seams: Mapping[str, tuple[str, str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        placements = dict(self.placements)
        if not placements or not all(
            isinstance(item, Placement) for item in placements.values()
        ):
            raise ModelValidationError(
                "ground truth placements must not be empty"
            )
        if any(
            key != placement.fragment_id
            for key, placement in placements.items()
        ):
            raise ModelValidationError(
                "ground truth placement keys must match fragment IDs"
            )
        adjacencies: set[tuple[str, str]] = set()
        for pair in self.adjacencies:
            if len(pair) != 2 or pair[0] == pair[1]:
                raise ModelValidationError(
                    "adjacencies must connect two different fragments"
                )
            normalized = tuple(sorted(pair))
            if not set(normalized).issubset(placements):
                raise ModelValidationError(
                    "adjacency references an unknown fragment"
                )
            adjacencies.add(normalized)  # type: ignore[arg-type]
        seams: dict[str, tuple[str, str]] = {}
        for seam_id, interfaces in self.seams.items():
            _text(seam_id, "seam_id")
            if len(interfaces) != 2 or interfaces[0] == interfaces[1]:
                raise ModelValidationError(
                    "ground truth seams must connect two different interfaces"
                )
            seams[seam_id] = tuple(interfaces)  # type: ignore[assignment]
        object.__setattr__(self, "placements", _mapping(placements, "placements"))
        object.__setattr__(self, "adjacencies", frozenset(adjacencies))
        object.__setattr__(self, "seams", _mapping(seams, "seams"))


@dataclass(frozen=True, slots=True)
class SyntheticDataset:
    id: str
    fragments: tuple[Fragment, ...]
    ground_truth: GroundTruth

    def __post_init__(self) -> None:
        _text(self.id, "id")
        fragments = tuple(self.fragments)
        if not fragments or not all(
            isinstance(item, Fragment) for item in fragments
        ):
            raise ModelValidationError(
                "fragments must contain Fragment values"
            )
        fragment_ids = [item.id for item in fragments]
        if len(fragment_ids) != len(set(fragment_ids)):
            raise ModelValidationError("fragment IDs must be unique")
        if set(fragment_ids) != set(self.ground_truth.placements):
            raise ModelValidationError(
                "ground truth must place every dataset fragment"
            )
        object.__setattr__(self, "fragments", fragments)


@dataclass(frozen=True, slots=True)
class BranchMetrics:
    branch_id: str
    adjacency_precision: float
    adjacency_recall: float
    placement_rmse_px: float
    median_reprojection_rmse_px: float
    p95_reprojection_error_px: float
    exact_adjacency_match: bool

    def __post_init__(self) -> None:
        _text(self.branch_id, "branch_id")
        for name in ("adjacency_precision", "adjacency_recall"):
            object.__setattr__(
                self, name, _rank_score(getattr(self, name), name)
            )
        for name in (
            "placement_rmse_px",
            "median_reprojection_rmse_px",
            "p95_reprojection_error_px",
        ):
            value = _finite(getattr(self, name), name)
            if value < 0.0:
                raise ModelValidationError(f"{name} must be non-negative")
            object.__setattr__(self, name, value)
        if not isinstance(self.exact_adjacency_match, bool):
            raise ModelValidationError(
                "exact_adjacency_match must be a bool"
            )


@dataclass(frozen=True, slots=True)
class ReconstructionResult:
    hypotheses: tuple[JoinHypothesis, ...]
    branches: tuple[ReconstructionBranch, ...]
    metrics: tuple[BranchMetrics, ...] = ()
    ground_truth_in_top3: bool | None = None

    def __post_init__(self) -> None:
        hypotheses = tuple(self.hypotheses)
        branches = tuple(self.branches)
        metrics = tuple(self.metrics)
        if not all(
            isinstance(item, JoinHypothesis) for item in hypotheses
        ):
            raise ModelValidationError(
                "hypotheses must contain JoinHypothesis values"
            )
        if not all(
            isinstance(item, ReconstructionBranch) for item in branches
        ):
            raise ModelValidationError(
                "branches must contain ReconstructionBranch values"
            )
        if not all(isinstance(item, BranchMetrics) for item in metrics):
            raise ModelValidationError(
                "metrics must contain BranchMetrics values"
            )
        hypothesis_ids = {item.id for item in hypotheses}
        dangling = sorted(
            {
                join_id
                for branch in branches
                for join_id in branch.join_ids
                if join_id not in hypothesis_ids
            }
        )
        if dangling:
            raise ModelValidationError(
                f"branches reference unknown joins: {dangling!r}"
            )
        if self.ground_truth_in_top3 is not None and not isinstance(
            self.ground_truth_in_top3, bool
        ):
            raise ModelValidationError(
                "ground_truth_in_top3 must be bool or None"
            )
        object.__setattr__(self, "hypotheses", hypotheses)
        object.__setattr__(self, "branches", branches)
        object.__setattr__(self, "metrics", metrics)


__all__ = [
    "BranchMetrics",
    "ChannelStatus",
    "Correspondence",
    "EVIDENCE_CHANNELS",
    "EvidenceChannel",
    "Fragment",
    "FrozenMapping",
    "GroundTruth",
    "Homography",
    "InterfaceObservation",
    "JoinHypothesis",
    "Keypoint",
    "Matrix3",
    "ModelValidationError",
    "Placement",
    "Point2D",
    "ReconstructionBranch",
    "ReconstructionResult",
    "SyntheticDataset",
    "identity_matrix",
    "unavailable_channel",
]
