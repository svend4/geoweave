"""Deterministic matching and bounded reconstruction for HeritageWeave.

The implementation is intentionally pure Python and small enough to audit. It
is an executable baseline: descriptor mutual matching, normalized DLT,
deterministic RANSAC, mutual top-k pruning, and a bounded beam that returns at
most three ranked branches.  Every ``rank_score`` is a ranking signal only.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from statistics import median

from .models import (
    BranchMetrics,
    Correspondence,
    EVIDENCE_CHANNELS,
    EvidenceChannel,
    Fragment,
    GroundTruth,
    Homography,
    InterfaceObservation,
    JoinHypothesis,
    Keypoint,
    Matrix3,
    Placement,
    Point2D,
    ReconstructionBranch,
    ReconstructionResult,
    SyntheticDataset,
    identity_matrix,
    unavailable_channel,
)


@dataclass(frozen=True, slots=True)
class EngineConfig:
    """Controls for the bounded, deterministic baseline."""

    descriptor_max_distance: float = 0.12
    ransac_threshold_px: float = 0.75
    ransac_max_trials: int = 96
    minimum_correspondences: int = 4
    minimum_inliers: int = 4
    geometry_weight: float = 0.35
    keypoint_weight: float = 0.65
    minimum_rank_score: float = 0.35
    top_k_per_interface: int = 2
    beam_width: int = 24
    max_branches: int = 3
    closure_threshold_px: float = 2.0

    def __post_init__(self) -> None:
        for name in (
            "descriptor_max_distance",
            "ransac_threshold_px",
            "geometry_weight",
            "keypoint_weight",
            "minimum_rank_score",
            "closure_threshold_px",
        ):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or float(value) < 0.0
            ):
                raise ValueError(f"{name} must be finite and non-negative")
        if self.descriptor_max_distance <= 0.0:
            raise ValueError("descriptor_max_distance must be positive")
        if self.ransac_threshold_px <= 0.0:
            raise ValueError("ransac_threshold_px must be positive")
        if self.geometry_weight + self.keypoint_weight <= 0.0:
            raise ValueError("at least one available channel weight is required")
        if not 0.0 <= self.minimum_rank_score <= 1.0:
            raise ValueError("minimum_rank_score must be in [0, 1]")
        for name in (
            "ransac_max_trials",
            "minimum_correspondences",
            "minimum_inliers",
            "top_k_per_interface",
            "beam_width",
            "max_branches",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if self.minimum_correspondences < 4 or self.minimum_inliers < 4:
            raise ValueError("homography estimation requires at least four points")
        if self.max_branches > self.beam_width:
            raise ValueError("max_branches cannot exceed beam_width")


def _matrix_product(left: Matrix3, right: Matrix3) -> Matrix3:
    values = []
    for row in range(3):
        for column in range(3):
            values.append(
                sum(left[row * 3 + k] * right[k * 3 + column] for k in range(3))
            )
    scale = values[8]
    if abs(scale) > 1e-15:
        values = [value / scale for value in values]
    return tuple(values)  # type: ignore[return-value]


def compose_homographies(outer: Homography, inner: Homography) -> Homography:
    """Return the transform ``outer(inner(point))``."""

    return Homography(_matrix_product(outer.matrix, inner.matrix))


def invert_homography(homography: Homography) -> Homography:
    """Return the exact inverse of a 3x3 homography."""

    m = homography.matrix
    determinant = (
        m[0] * (m[4] * m[8] - m[5] * m[7])
        - m[1] * (m[3] * m[8] - m[5] * m[6])
        + m[2] * (m[3] * m[7] - m[4] * m[6])
    )
    if abs(determinant) <= 1e-12:
        raise ValueError("homography is singular")
    inverse = (
        (m[4] * m[8] - m[5] * m[7]) / determinant,
        (m[2] * m[7] - m[1] * m[8]) / determinant,
        (m[1] * m[5] - m[2] * m[4]) / determinant,
        (m[5] * m[6] - m[3] * m[8]) / determinant,
        (m[0] * m[8] - m[2] * m[6]) / determinant,
        (m[2] * m[3] - m[0] * m[5]) / determinant,
        (m[3] * m[7] - m[4] * m[6]) / determinant,
        (m[1] * m[6] - m[0] * m[7]) / determinant,
        (m[0] * m[4] - m[1] * m[3]) / determinant,
    )
    if abs(inverse[8]) > 1e-15:
        scale = inverse[8]
        inverse = tuple(value / scale for value in inverse)  # type: ignore[assignment]
    return Homography(inverse)


def apply_homography(homography: Homography, point: Point2D) -> Point2D:
    """Map one point and reject a point at projective infinity."""

    m = homography.matrix
    denominator = m[6] * point.x + m[7] * point.y + m[8]
    if abs(denominator) <= 1e-12:
        raise ValueError("homography maps point to infinity")
    return Point2D(
        (m[0] * point.x + m[1] * point.y + m[2]) / denominator,
        (m[3] * point.x + m[4] * point.y + m[5]) / denominator,
    )


def _solve_linear(matrix: list[list[float]], vector: list[float]) -> list[float]:
    size = len(vector)
    augmented = [list(row) + [vector[index]] for index, row in enumerate(matrix)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) <= 1e-11:
            raise ValueError("degenerate homography sample")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            if abs(factor) <= 1e-18:
                continue
            augmented[row] = [
                value - factor * pivot_value
                for value, pivot_value in zip(augmented[row], augmented[column])
            ]
    return [augmented[index][-1] for index in range(size)]


def _normalization(points: Sequence[Point2D]) -> tuple[Matrix3, tuple[Point2D, ...]]:
    mean_x = sum(point.x for point in points) / len(points)
    mean_y = sum(point.y for point in points) / len(points)
    mean_distance = sum(
        math.hypot(point.x - mean_x, point.y - mean_y) for point in points
    ) / len(points)
    if mean_distance <= 1e-12:
        raise ValueError("degenerate point cloud")
    scale = math.sqrt(2.0) / mean_distance
    transform: Matrix3 = (
        scale,
        0.0,
        -scale * mean_x,
        0.0,
        scale,
        -scale * mean_y,
        0.0,
        0.0,
        1.0,
    )
    normalized = tuple(
        Point2D(scale * (point.x - mean_x), scale * (point.y - mean_y))
        for point in points
    )
    return transform, normalized


def _fit_matrix(correspondences: Sequence[Correspondence]) -> Matrix3:
    if len(correspondences) < 4:
        raise ValueError("homography needs at least four correspondences")
    source_transform, sources = _normalization(
        [item.source_point for item in correspondences]
    )
    target_transform, targets = _normalization(
        [item.target_point for item in correspondences]
    )
    design: list[list[float]] = []
    observations: list[float] = []
    for source, target in zip(sources, targets):
        x, y = source.x, source.y
        u, v = target.x, target.y
        design.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y])
        observations.append(u)
        design.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y])
        observations.append(v)
    normal = [[0.0 for _ in range(8)] for _ in range(8)]
    rhs = [0.0 for _ in range(8)]
    for row, observed in zip(design, observations):
        for left in range(8):
            rhs[left] += row[left] * observed
            for right in range(8):
                normal[left][right] += row[left] * row[right]
    solution = _solve_linear(normal, rhs)
    normalized_matrix: Matrix3 = tuple([*solution, 1.0])  # type: ignore[assignment]
    target_inverse = invert_homography(Homography(target_transform)).matrix
    denormalized = _matrix_product(
        target_inverse, _matrix_product(normalized_matrix, source_transform)
    )
    return denormalized


def _residual(matrix: Matrix3, correspondence: Correspondence) -> float:
    projected = apply_homography(Homography(matrix), correspondence.source_point)
    return math.hypot(
        projected.x - correspondence.target_point.x,
        projected.y - correspondence.target_point.y,
    )

def _descriptor_distance(left: Keypoint, right: Keypoint) -> float:
    if len(left.descriptor) != len(right.descriptor):
        return math.inf
    return math.sqrt(
        sum(
            (left_value - right_value) ** 2
            for left_value, right_value in zip(left.descriptor, right.descriptor)
        )
    )


def match_keypoints(
    source: Sequence[Keypoint],
    target: Sequence[Keypoint],
    *,
    max_distance: float = EngineConfig().descriptor_max_distance,
) -> tuple[Correspondence, ...]:
    """Return deterministic mutual-nearest descriptor matches."""

    source_points = sorted(source, key=lambda item: item.id)
    target_points = sorted(target, key=lambda item: item.id)
    if not source_points or not target_points:
        return ()

    source_choice: dict[str, tuple[float, Keypoint]] = {}
    for source_point in source_points:
        ranked = sorted(
            (
                (_descriptor_distance(source_point, target_point), target_point.id, target_point)
                for target_point in target_points
            ),
            key=lambda item: (item[0], item[1]),
        )
        distance, _target_id, selected = ranked[0]
        if distance <= max_distance:
            source_choice[source_point.id] = (distance, selected)

    target_choice: dict[str, Keypoint] = {}
    for target_point in target_points:
        ranked = sorted(
            (
                (_descriptor_distance(source_point, target_point), source_point.id, source_point)
                for source_point in source_points
            ),
            key=lambda item: (item[0], item[1]),
        )
        distance, _source_id, selected = ranked[0]
        if distance <= max_distance:
            target_choice[target_point.id] = selected

    correspondences: list[Correspondence] = []
    for source_point in source_points:
        choice = source_choice.get(source_point.id)
        if choice is None:
            continue
        distance, target_point = choice
        if target_choice.get(target_point.id) != source_point:
            continue
        identity = f"{source_point.id}\x1f{target_point.id}"
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
        correspondences.append(
            Correspondence(
                id=f"corr:{digest}",
                source_keypoint_id=source_point.id,
                target_keypoint_id=target_point.id,
                source_point=source_point.point,
                target_point=target_point.point,
                descriptor_distance=distance,
            )
        )
    return tuple(correspondences)


def _unrank_combination(count: int, choose: int, rank: int) -> tuple[int, ...]:
    """Map a lexicographic combination rank to indices without enumeration."""

    if not 0 <= rank < math.comb(count, choose):
        raise ValueError("combination rank is out of range")
    selected: list[int] = []
    start = 0
    remaining = choose
    while remaining:
        for candidate in range(start, count):
            suffix_count = math.comb(count - candidate - 1, remaining - 1)
            if rank < suffix_count:
                selected.append(candidate)
                start = candidate + 1
                remaining -= 1
                break
            rank -= suffix_count
    return tuple(selected)


def _ransac_samples(
    correspondences: Sequence[Correspondence], max_trials: int
) -> tuple[tuple[int, ...], ...]:
    """Select deterministic, well-distributed samples without ID-prefix bias."""

    total = math.comb(len(correspondences), 4)
    if total <= max_trials:
        ranks = range(total)
    else:
        seed_material = "\x1f".join(
            (
                f"{item.id}:{item.source_point.x:.17g}:"
                f"{item.source_point.y:.17g}:{item.target_point.x:.17g}:"
                f"{item.target_point.y:.17g}"
            )
            for item in correspondences
        )
        digest = hashlib.sha256(seed_material.encode("utf-8")).digest()
        start = int.from_bytes(digest[:8], "big") % total
        step = 1 + int.from_bytes(digest[8:16], "big") % (total - 1)
        while math.gcd(step, total) != 1:
            step = 1 + (step % (total - 1))
        ranks = sorted((start + index * step) % total for index in range(max_trials))
    return tuple(_unrank_combination(len(correspondences), 4, rank) for rank in ranks)


def estimate_homography_ransac(
    correspondences: Sequence[Correspondence],
    *,
    evaluation_correspondences: Sequence[Correspondence] = (),
    threshold_px: float = EngineConfig().ransac_threshold_px,
    max_trials: int = EngineConfig().ransac_max_trials,
    minimum_inliers: int = EngineConfig().minimum_inliers,
) -> Homography | None:
    """Fit on one set and retain disjoint held-out evaluation residuals."""

    ordered = tuple(sorted(correspondences, key=lambda item: item.id))
    evaluation = tuple(
        sorted(evaluation_correspondences, key=lambda item: item.id)
    )
    if {item.id for item in ordered} & {item.id for item in evaluation}:
        raise ValueError("fit and held-out correspondence IDs must be disjoint")
    if len(ordered) < 4:
        return None
    best_matrix: Matrix3 | None = None
    best_inliers: tuple[Correspondence, ...] = ()
    best_key: tuple[int, float, tuple[str, ...]] | None = None
    for indices in _ransac_samples(ordered, max_trials):
        sample = tuple(ordered[index] for index in indices)
        try:
            matrix = _fit_matrix(sample)
            residuals = tuple(_residual(matrix, item) for item in ordered)
        except (ValueError, OverflowError):
            continue
        inliers = tuple(
            item
            for item, residual in zip(ordered, residuals)
            if residual <= threshold_px
        )
        if len(inliers) < minimum_inliers:
            continue
        inlier_residuals = sorted(
            _residual(matrix, item) for item in inliers
        )
        key = (
            -len(inliers),
            median(inlier_residuals),
            tuple(item.id for item in sample),
        )
        if best_key is None or key < best_key:
            best_key = key
            best_matrix = matrix
            best_inliers = inliers
    if best_matrix is None or len(best_inliers) < minimum_inliers:
        return None
    try:
        refined = _fit_matrix(best_inliers)
    except ValueError:
        refined = best_matrix
    residual_map = {item.id: _residual(refined, item) for item in ordered}
    refined_inliers = tuple(
        item.id
        for item in ordered
        if residual_map[item.id] <= threshold_px
    )
    if len(refined_inliers) < minimum_inliers:
        residual_map = {item.id: _residual(best_matrix, item) for item in ordered}
        refined = best_matrix
        refined_inliers = tuple(item.id for item in best_inliers)
    residual_map.update(
        {item.id: _residual(refined, item) for item in evaluation}
    )
    return Homography(
        matrix=refined,
        inlier_ids=refined_inliers,
        evaluation_ids=tuple(item.id for item in evaluation),
        residuals=residual_map,
    )


def split_fit_and_evaluation(
    correspondences: Sequence[Correspondence],
) -> tuple[tuple[Correspondence, ...], tuple[Correspondence, ...]]:
    """Reserve a deterministic 25% hold-out while retaining at least four fits."""

    ordered = tuple(sorted(correspondences, key=lambda item: item.id))
    evaluation_count = min(max(0, len(ordered) // 4), max(0, len(ordered) - 4))
    if evaluation_count == 0:
        return ordered, ()
    ranked = sorted(
        ordered,
        key=lambda item: (
            hashlib.sha256(item.id.encode("utf-8")).digest(),
            item.id,
        ),
    )
    evaluation_ids = {item.id for item in ranked[:evaluation_count]}
    fit = tuple(item for item in ordered if item.id not in evaluation_ids)
    evaluation = tuple(item for item in ordered if item.id in evaluation_ids)
    return fit, evaluation


def _interface_keypoints(
    fragment: Fragment, interface: InterfaceObservation
) -> tuple[Keypoint, ...]:
    wanted = set(interface.keypoint_ids)
    return tuple(item for item in fragment.keypoints if item.id in wanted)


def _contour_rank(
    source: InterfaceObservation,
    target: InterfaceObservation,
    homography: Homography,
    scale_px: float,
) -> tuple[float, float]:
    projected = tuple(
        apply_homography(homography, point) for point in source.contour
    )

    def nearest(point: Point2D, candidates: Sequence[Point2D]) -> float:
        return min(
            math.hypot(point.x - other.x, point.y - other.y)
            for other in candidates
        )

    distances = [nearest(point, target.contour) for point in projected]
    distances.extend(nearest(point, projected) for point in target.contour)
    chamfer_rmse = math.sqrt(
        sum(distance * distance for distance in distances) / len(distances)
    )
    score = math.exp(-chamfer_rmse / max(1e-9, scale_px))
    return min(1.0, max(0.0, score)), chamfer_rmse


def _hypothesis_id(
    source_fragment: Fragment,
    source_interface: InterfaceObservation,
    target_fragment: Fragment,
    target_interface: InterfaceObservation,
) -> str:
    source_short = source_fragment.id.removeprefix("fragment:")
    target_short = target_fragment.id.removeprefix("fragment:")
    return (
        f"seam:{source_short}-{source_interface.name}--"
        f"{target_short}-{target_interface.name}"
    )


def score_interface_pair(
    source_fragment: Fragment,
    source_interface: InterfaceObservation,
    target_fragment: Fragment,
    target_interface: InterfaceObservation,
    config: EngineConfig = EngineConfig(),
) -> JoinHypothesis | None:
    """Build one explainable join hypothesis for two observed interfaces."""

    correspondences = match_keypoints(
        _interface_keypoints(source_fragment, source_interface),
        _interface_keypoints(target_fragment, target_interface),
        max_distance=config.descriptor_max_distance,
    )
    if len(correspondences) < config.minimum_correspondences:
        return None
    fit_correspondences, evaluation_correspondences = split_fit_and_evaluation(
        correspondences
    )
    homography = estimate_homography_ransac(
        fit_correspondences,
        evaluation_correspondences=evaluation_correspondences,
        threshold_px=config.ransac_threshold_px,
        max_trials=config.ransac_max_trials,
        minimum_inliers=config.minimum_inliers,
    )
    if homography is None:
        return None
    inlier_residuals = [
        homography.residuals[item_id] for item_id in homography.inlier_ids
    ]
    residual_median = median(inlier_residuals)
    inlier_ratio = len(homography.inlier_ids) / len(fit_correspondences)
    evaluation_residuals = [
        homography.residuals[item_id] for item_id in homography.evaluation_ids
    ]
    held_out_rmse = (
        math.sqrt(
            sum(value * value for value in evaluation_residuals)
            / len(evaluation_residuals)
        )
        if evaluation_residuals
        else None
    )
    descriptor_median = median(
        item.descriptor_distance for item in fit_correspondences
    )
    descriptor_rank = max(
        0.0, 1.0 - descriptor_median / config.descriptor_max_distance
    )
    residual_rank = math.exp(
        -residual_median / config.ransac_threshold_px
    )
    keypoint_rank = min(
        1.0,
        max(
            0.0,
            0.50 * inlier_ratio
            + 0.30 * residual_rank
            + 0.20 * descriptor_rank,
        ),
    )
    geometry_rank, chamfer_rmse = _contour_rank(
        source_interface,
        target_interface,
        homography,
        max(1.0, 2.0 * config.ransac_threshold_px),
    )
    weight_sum = config.geometry_weight + config.keypoint_weight
    rank_score = (
        config.geometry_weight * geometry_rank
        + config.keypoint_weight * keypoint_rank
    ) / weight_sum
    channels = {
        "geometry": EvidenceChannel(
            status="available",
            rank_score=geometry_rank,
            details={
                "method": "symmetric-interface-chamfer-v1",
                "conditioning": "evaluated-after-keypoint-derived-homography",
                "independent_channel": False,
                "chamfer_rmse_px": chamfer_rmse,
                "source_contour_points": len(source_interface.contour),
                "target_contour_points": len(target_interface.contour),
            },
        ),
        "keypoints": EvidenceChannel(
            status="available",
            rank_score=keypoint_rank,
            details={
                "method": "mutual-nearest+dlt-ransac-v1",
                "correspondence_count": len(correspondences),
                "fit_correspondence_count": len(fit_correspondences),
                "held_out_correspondence_count": len(evaluation_correspondences),
                "inlier_count": len(homography.inlier_ids),
                "inlier_ratio": inlier_ratio,
                "median_fit_residual_px": residual_median,
                "held_out_reprojection_rmse_px": held_out_rmse,
                "median_descriptor_distance": descriptor_median,
            },
        ),
        "material": unavailable_channel(
            "material classifier is outside bounded spike scope"
        ),
        "ink": unavailable_channel(
            "ink classifier is outside bounded spike scope"
        ),
        "text": unavailable_channel(
            "OCR and reading order are outside bounded spike scope"
        ),
    }
    if set(channels) != set(EVIDENCE_CHANNELS):
        raise RuntimeError("internal evidence channel mismatch")
    return JoinHypothesis(
        id=_hypothesis_id(
            source_fragment,
            source_interface,
            target_fragment,
            target_interface,
        ),
        source_fragment_id=source_fragment.id,
        target_fragment_id=target_fragment.id,
        source_interface_id=source_interface.id,
        target_interface_id=target_interface.id,
        homography=homography,
        correspondences=correspondences,
        channels=channels,
        rank_score=rank_score,
        evidence={
            "algorithm": "heritageweave-interface-matcher-v1",
            "score_semantics": "rank_score_not_probability",
            "unavailable_channels_excluded_from_rank": True,
            "geometry_channel_is_conditional": True,
            "fit_correspondence_ids": [
                item.id for item in fit_correspondences
            ],
            "held_out_evaluation_ids": [
                item.id for item in evaluation_correspondences
            ],
            "geometry_weight": config.geometry_weight,
            "keypoint_weight": config.keypoint_weight,
        },
    )


def generate_hypotheses(
    fragments: Iterable[Fragment],
    config: EngineConfig = EngineConfig(),
) -> tuple[JoinHypothesis, ...]:
    """Compare every cross-fragment interface pair deterministically."""

    ordered = tuple(sorted(fragments, key=lambda item: item.id))
    if len({item.id for item in ordered}) != len(ordered):
        raise ValueError("fragment IDs must be unique")
    hypotheses: list[JoinHypothesis] = []
    for source_index, source_fragment in enumerate(ordered):
        for target_fragment in ordered[source_index + 1 :]:
            for source_interface in sorted(
                source_fragment.interfaces, key=lambda item: item.id
            ):
                for target_interface in sorted(
                    target_fragment.interfaces, key=lambda item: item.id
                ):
                    hypothesis = score_interface_pair(
                        source_fragment,
                        source_interface,
                        target_fragment,
                        target_interface,
                        config,
                    )
                    if (
                        hypothesis is not None
                        and hypothesis.rank_score >= config.minimum_rank_score
                    ):
                        hypotheses.append(hypothesis)
    hypotheses.sort(key=lambda item: (-item.rank_score, item.id))
    return tuple(hypotheses)


def mutual_top_k(
    hypotheses: Iterable[JoinHypothesis],
    k: int = EngineConfig().top_k_per_interface,
) -> tuple[JoinHypothesis, ...]:
    """Keep a join only when it is top-k for both factual interfaces."""

    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("k must be a positive integer")
    ordered = tuple(
        sorted(hypotheses, key=lambda item: (-item.rank_score, item.id))
    )
    rankings: dict[str, list[int]] = defaultdict(list)
    for index, hypothesis in enumerate(ordered):
        rankings[hypothesis.source_interface_id].append(index)
        rankings[hypothesis.target_interface_id].append(index)
    top = {
        interface_id: set(indices[:k])
        for interface_id, indices in rankings.items()
    }
    return tuple(
        hypothesis
        for index, hypothesis in enumerate(ordered)
        if index in top[hypothesis.source_interface_id]
        and index in top[hypothesis.target_interface_id]
    )

@dataclass(slots=True)
class _BeamState:
    placements: dict[str, Homography]
    tree_join_ids: tuple[str, ...]
    rank_sum: float


def _state_score(state: _BeamState, fragment_count: int) -> float:
    join_mean = (
        state.rank_sum / len(state.tree_join_ids)
        if state.tree_join_ids
        else 0.0
    )
    coverage = len(state.placements) / max(1, fragment_count)
    return 0.80 * join_mean + 0.20 * coverage


def _state_signature(state: _BeamState) -> tuple[object, ...]:
    matrices = tuple(
        (
            fragment_id,
            tuple(round(value, 6) for value in state.placements[fragment_id].matrix),
        )
        for fragment_id in sorted(state.placements)
    )
    return tuple(sorted(state.tree_join_ids)), matrices


def _join_consistency_rmse(
    hypothesis: JoinHypothesis,
    placements: dict[str, Homography],
) -> float:
    source_placement = placements[hypothesis.source_fragment_id]
    target_placement = placements[hypothesis.target_fragment_id]
    squared: list[float] = []
    for correspondence in hypothesis.correspondences:
        observed = apply_homography(
            source_placement, correspondence.source_point
        )
        target_local = apply_homography(
            hypothesis.homography, correspondence.source_point
        )
        predicted = apply_homography(target_placement, target_local)
        squared.append(
            (observed.x - predicted.x) ** 2
            + (observed.y - predicted.y) ** 2
        )
    return math.sqrt(sum(squared) / len(squared))


def _close_branch(
    state: _BeamState,
    hypotheses: Sequence[JoinHypothesis],
    config: EngineConfig,
) -> tuple[tuple[str, ...], tuple[tuple[str, float], ...]]:
    selected = list(state.tree_join_ids)
    selected_set = set(selected)
    hypothesis_by_id = {item.id: item for item in hypotheses}
    used_interfaces = {
        interface_id
        for join_id in selected
        for interface_id in (
            hypothesis_by_id[join_id].source_interface_id,
            hypothesis_by_id[join_id].target_interface_id,
        )
    }
    closure_errors: list[tuple[str, float]] = []
    for hypothesis in hypotheses:
        if hypothesis.id in selected_set:
            continue
        if (
            hypothesis.source_fragment_id not in state.placements
            or hypothesis.target_fragment_id not in state.placements
            or hypothesis.source_interface_id in used_interfaces
            or hypothesis.target_interface_id in used_interfaces
        ):
            continue
        error = _join_consistency_rmse(hypothesis, state.placements)
        if error <= config.closure_threshold_px:
            selected.append(hypothesis.id)
            selected_set.add(hypothesis.id)
            used_interfaces.add(hypothesis.source_interface_id)
            used_interfaces.add(hypothesis.target_interface_id)
            closure_errors.append((hypothesis.id, error))
    return tuple(selected), tuple(closure_errors)


def beam_reconstruct(
    fragments: Iterable[Fragment],
    hypotheses: Iterable[JoinHypothesis],
    config: EngineConfig = EngineConfig(),
) -> tuple[ReconstructionBranch, ...]:
    """Return at most ``max_branches`` deterministic reconstruction branches."""

    fragment_list = tuple(sorted(fragments, key=lambda item: item.id))
    candidate_list = tuple(
        sorted(hypotheses, key=lambda item: (-item.rank_score, item.id))
    )
    if not fragment_list:
        return ()
    fragment_ids = {item.id for item in fragment_list}
    for hypothesis in candidate_list:
        if not {
            hypothesis.source_fragment_id,
            hypothesis.target_fragment_id,
        }.issubset(fragment_ids):
            raise ValueError("hypothesis references an unknown fragment")
    hypothesis_by_id = {item.id: item for item in candidate_list}
    anchor_id = fragment_list[0].id
    beam = [
        _BeamState(
            placements={anchor_id: Homography(identity_matrix())},
            tree_join_ids=(),
            rank_sum=0.0,
        )
    ]
    for _step in range(max(0, len(fragment_list) - 1)):
        children: list[_BeamState] = []
        for state in beam:
            used_interfaces = {
                interface_id
                for join_id in state.tree_join_ids
                for interface_id in (
                    hypothesis_by_id[join_id].source_interface_id,
                    hypothesis_by_id[join_id].target_interface_id,
                )
            }
            for hypothesis in candidate_list:
                if hypothesis.id in state.tree_join_ids:
                    continue
                source_placed = hypothesis.source_fragment_id in state.placements
                target_placed = hypothesis.target_fragment_id in state.placements
                if source_placed == target_placed:
                    continue
                if (
                    hypothesis.source_interface_id in used_interfaces
                    or hypothesis.target_interface_id in used_interfaces
                ):
                    continue
                placements = dict(state.placements)
                if source_placed:
                    source_placement = placements[hypothesis.source_fragment_id]
                    target_placement = compose_homographies(
                        source_placement,
                        invert_homography(hypothesis.homography),
                    )
                    placements[hypothesis.target_fragment_id] = target_placement
                else:
                    target_placement = placements[hypothesis.target_fragment_id]
                    source_placement = compose_homographies(
                        target_placement, hypothesis.homography
                    )
                    placements[hypothesis.source_fragment_id] = source_placement
                children.append(
                    _BeamState(
                        placements=placements,
                        tree_join_ids=(*state.tree_join_ids, hypothesis.id),
                        rank_sum=state.rank_sum + hypothesis.rank_score,
                    )
                )
        if not children:
            break
        unique: dict[tuple[object, ...], _BeamState] = {}
        for child in sorted(
            children,
            key=lambda item: (
                -_state_score(item, len(fragment_list)),
                tuple(sorted(item.tree_join_ids)),
            ),
        ):
            unique.setdefault(_state_signature(child), child)
        beam = list(unique.values())[: config.beam_width]

    complete = [
        state for state in beam if len(state.placements) == len(fragment_list)
    ]
    finalists = complete if complete else beam
    finalist_rows: list[
        tuple[
            float,
            tuple[str, ...],
            _BeamState,
            tuple[tuple[str, float], ...],
            tuple[str, ...],
        ]
    ] = []
    for state in finalists:
        full_join_ids, closure_rows = _close_branch(
            state, candidate_list, config
        )
        closure_ids = tuple(join_id for join_id, _error in closure_rows)
        variants = [(full_join_ids, ())]
        variants.extend(
            (
                tuple(
                    join_id
                    for join_id in full_join_ids
                    if join_id != omitted_id
                ),
                (omitted_id,),
            )
            for omitted_id in closure_ids
        )
        for join_ids, omitted_ids in variants:
            selected_scores = [
                hypothesis_by_id[item].rank_score for item in join_ids
            ]
            mean_score = (
                sum(selected_scores) / len(selected_scores)
                if selected_scores
                else 0.0
            )
            fragment_coverage = len(state.placements) / len(fragment_list)
            evidence_coverage = len(join_ids) / max(1, len(candidate_list))
            selected_closure_rows = tuple(
                (join_id, error)
                for join_id, error in closure_rows
                if join_id in join_ids
            )
            closure_quality = (
                sum(
                    math.exp(-error / config.closure_threshold_px)
                    for _join_id, error in selected_closure_rows
                )
                / len(selected_closure_rows)
                if selected_closure_rows
                else 1.0
            )
            rank_score = min(
                1.0,
                max(
                    0.0,
                    0.55 * mean_score
                    + 0.10 * fragment_coverage
                    + 0.30 * evidence_coverage
                    + 0.05 * closure_quality,
                ),
            )
            finalist_rows.append(
                (
                    rank_score,
                    join_ids,
                    state,
                    selected_closure_rows,
                    omitted_ids,
                )
            )
    finalist_rows.sort(
        key=lambda item: (
            -item[0],
            tuple(sorted(item[1])),
            tuple(sorted(item[2].tree_join_ids)),
        )
    )

    branches: list[ReconstructionBranch] = []
    selected_join_sets: set[frozenset[str]] = set()
    for (
        rank_score,
        join_ids,
        state,
        closure_rows,
        omitted_ids,
    ) in finalist_rows:
        join_set = frozenset(join_ids)
        if join_set in selected_join_sets:
            continue
        selected_join_sets.add(join_set)
        identity = "\x1f".join(
            [
                *sorted(join_ids),
                *(
                    f"{fragment_id}:"
                    + ",".join(
                        f"{value:.6f}"
                        for value in state.placements[fragment_id].matrix
                    )
                    for fragment_id in sorted(state.placements)
                ),
            ]
        )
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
        branches.append(
            ReconstructionBranch(
                id=f"branch:{digest}",
                placements={
                    fragment_id: Placement(fragment_id, homography)
                    for fragment_id, homography in sorted(state.placements.items())
                },
                join_ids=join_ids,
                rank_score=rank_score,
                diagnostics={
                    "algorithm": "bounded-beam-v1",
                    "score_semantics": "rank_score_not_probability",
                    "tree_join_ids": list(state.tree_join_ids),
                    "closure_join_ids": [
                        item for item in join_ids if item not in state.tree_join_ids
                    ],
                    "closure_rmse_px": {
                        join_id: error for join_id, error in closure_rows
                    },
                    "omitted_consistent_join_ids": list(omitted_ids),
                    "selected_join_set_distinct": True,
                    "placed_count": len(state.placements),
                    "fragment_count": len(fragment_list),
                },
            )
        )
        if len(branches) >= config.max_branches:
            break
    return tuple(branches)


def _percentile(values: Sequence[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1))
    return ordered[index]


def evaluate_branches(
    branches: Iterable[ReconstructionBranch],
    hypotheses: Iterable[JoinHypothesis],
    fragments: Iterable[Fragment],
    ground_truth: GroundTruth,
) -> tuple[BranchMetrics, ...]:
    """Measure adjacency, aligned placement, and held-out reprojection error."""

    branch_list = tuple(branches)
    hypothesis_by_id = {item.id: item for item in hypotheses}
    fragment_by_id = {item.id: item for item in fragments}
    truth_adjacencies = ground_truth.adjacencies
    truth_anchor_id = sorted(ground_truth.placements)[0]
    metrics: list[BranchMetrics] = []
    for branch in branch_list:
        selected = [hypothesis_by_id[item] for item in branch.join_ids]
        predicted_adjacencies = {
            item.fragment_pair for item in selected
        }
        true_positives = len(predicted_adjacencies & truth_adjacencies)
        precision = (
            true_positives / len(predicted_adjacencies)
            if predicted_adjacencies
            else 0.0
        )
        recall = (
            true_positives / len(truth_adjacencies)
            if truth_adjacencies
            else 1.0
        )

        point_errors: list[float] = []
        if truth_anchor_id in branch.placements:
            predicted_anchor = branch.placements[truth_anchor_id].homography
            truth_anchor = ground_truth.placements[truth_anchor_id].homography
            alignment = compose_homographies(
                truth_anchor, invert_homography(predicted_anchor)
            )
        else:
            alignment = Homography(identity_matrix())
        for fragment_id, truth_placement in sorted(
            ground_truth.placements.items()
        ):
            fragment = fragment_by_id[fragment_id]
            predicted = branch.placements.get(fragment_id)
            if predicted is None:
                point_errors.extend(
                    [max(fragment.width, fragment.height)] * len(fragment.contour)
                )
                continue
            aligned = compose_homographies(alignment, predicted.homography)
            for point in fragment.contour:
                expected = apply_homography(truth_placement.homography, point)
                observed = apply_homography(aligned, point)
                point_errors.append(
                    math.hypot(expected.x - observed.x, expected.y - observed.y)
                )
        placement_rmse = math.sqrt(
            sum(value * value for value in point_errors) / len(point_errors)
        )

        join_rmses: list[float] = []
        all_residuals: list[float] = []
        for hypothesis in selected:
            residuals = [
                hypothesis.homography.residuals[item]
                for item in hypothesis.homography.evaluation_ids
            ]
            if residuals:
                join_rmses.append(
                    math.sqrt(
                        sum(value * value for value in residuals) / len(residuals)
                    )
                )
                all_residuals.extend(residuals)
        metrics.append(
            BranchMetrics(
                branch_id=branch.id,
                adjacency_precision=precision,
                adjacency_recall=recall,
                placement_rmse_px=placement_rmse,
                median_reprojection_rmse_px=(
                    median(join_rmses) if join_rmses else 0.0
                ),
                p95_reprojection_error_px=_percentile(all_residuals, 0.95),
                exact_adjacency_match=(
                    predicted_adjacencies == truth_adjacencies
                ),
            )
        )
    return tuple(metrics)


def reconstruct(
    dataset_or_fragments: SyntheticDataset | Iterable[Fragment],
    *,
    ground_truth: GroundTruth | None = None,
    config: EngineConfig = EngineConfig(),
) -> ReconstructionResult:
    """Run matching before, and independently from, optional evaluation truth."""

    if isinstance(dataset_or_fragments, SyntheticDataset):
        fragments = dataset_or_fragments.fragments
        if ground_truth is None:
            ground_truth = dataset_or_fragments.ground_truth
    else:
        fragments = tuple(dataset_or_fragments)
    raw = generate_hypotheses(fragments, config)
    hypotheses = mutual_top_k(raw, config.top_k_per_interface)
    branches = beam_reconstruct(fragments, hypotheses, config)
    metrics = (
        evaluate_branches(branches, hypotheses, fragments, ground_truth)
        if ground_truth is not None
        else ()
    )
    ground_truth_in_top3 = (
        any(
            metric.exact_adjacency_match
            and metric.placement_rmse_px <= 1.5
            for metric in metrics[:3]
        )
        if ground_truth is not None
        else None
    )
    return ReconstructionResult(
        hypotheses=hypotheses,
        branches=branches,
        metrics=metrics,
        ground_truth_in_top3=ground_truth_in_top3,
    )


__all__ = [
    "EngineConfig",
    "apply_homography",
    "beam_reconstruct",
    "compose_homographies",
    "estimate_homography_ransac",
    "evaluate_branches",
    "generate_hypotheses",
    "invert_homography",
    "match_keypoints",
    "mutual_top_k",
    "reconstruct",
    "score_interface_pair",
    "split_fit_and_evaluation",
]