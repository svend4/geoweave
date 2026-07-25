"""Explainable, deterministic boundary matching for GeoWeave."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from collections import defaultdict
from collections.abc import Iterable

from .geometry import (
    correlation_similarity,
    label_jaccard,
    normalized_rmse,
    relative_transform,
    sides_are_compatible,
)
from .models import BoundarySignature, EdgeKey, MapFragment, MatchHypothesis


@dataclass(frozen=True, slots=True)
class MatchingConfig:
    """Weights and pruning controls for :func:`generate_hypotheses`."""

    rmse_weight: float = 0.35
    correlation_weight: float = 0.30
    label_weight: float = 0.25
    boundary_confidence_weight: float = 0.10
    sample_count: int = 64
    top_k_per_edge: int = 3
    min_confidence: float = 0.0
    allow_reversed_profiles: bool = True
    mutual_top_k: bool = True
    require_same_crs: bool = True

    def __post_init__(self) -> None:
        weights = (
            self.rmse_weight,
            self.correlation_weight,
            self.label_weight,
            self.boundary_confidence_weight,
        )
        if not all(
            isinstance(weight, (int, float))
            and not isinstance(weight, bool)
            and math.isfinite(float(weight))
            and weight >= 0
            for weight in weights
        ):
            raise ValueError("matching weights must be finite and non-negative")
        if sum(weights) <= 0:
            raise ValueError("at least one matching weight must be positive")
        if (
            isinstance(self.sample_count, bool)
            or not isinstance(self.sample_count, int)
            or self.sample_count <= 0
        ):
            raise ValueError("sample_count must be a positive integer")
        if (
            isinstance(self.top_k_per_edge, bool)
            or not isinstance(self.top_k_per_edge, int)
            or self.top_k_per_edge <= 0
        ):
            raise ValueError("top_k_per_edge must be a positive integer")
        if (
            isinstance(self.min_confidence, bool)
            or not isinstance(self.min_confidence, (int, float))
            or not math.isfinite(float(self.min_confidence))
            or not 0.0 <= float(self.min_confidence) <= 1.0
        ):
            raise ValueError("min_confidence must be between 0 and 1")

    @property
    def weight_sum(self) -> float:
        return (
            self.rmse_weight
            + self.correlation_weight
            + self.label_weight
            + self.boundary_confidence_weight
        )


def _shape_scores(
    source: BoundarySignature,
    target: BoundarySignature,
    config: MatchingConfig,
) -> tuple[float, float, bool]:
    if not source.profile or not target.profile:
        return 0.0, 0.0, False

    def scores(profile: tuple[float, ...]) -> tuple[float, float]:
        rmse_score = 1.0 - normalized_rmse(
            source.profile, profile, config.sample_count
        )
        correlation_score = correlation_similarity(
            source.profile, profile, config.sample_count
        )
        return rmse_score, correlation_score

    direct = scores(target.profile)
    if not config.allow_reversed_profiles:
        return direct[0], direct[1], False
    reversed_scores = scores(tuple(reversed(target.profile)))
    direct_weighted = (
        config.rmse_weight * direct[0]
        + config.correlation_weight * direct[1]
    )
    reversed_weighted = (
        config.rmse_weight * reversed_scores[0]
        + config.correlation_weight * reversed_scores[1]
    )
    if reversed_weighted > direct_weighted + 1e-15:
        return reversed_scores[0], reversed_scores[1], True
    return direct[0], direct[1], False


def score_boundaries(
    source: BoundarySignature,
    target: BoundarySignature,
    config: MatchingConfig = MatchingConfig(),
) -> tuple[dict[str, float], float, bool]:
    """Score a compatible pair and return components, total, and orientation."""

    if not sides_are_compatible(source.side, target.side):
        raise ValueError("boundary sides are not compatible")
    rmse_score, correlation_score, reversed_profile = _shape_scores(
        source, target, config
    )
    components = {
        "profile_rmse": rmse_score,
        "profile_correlation": correlation_score,
        "labels": label_jaccard(source.labels, target.labels),
        "boundary_confidence": (
            float(source.confidence) + float(target.confidence)
        )
        / 2.0,
    }
    confidence = (
        config.rmse_weight * components["profile_rmse"]
        + config.correlation_weight * components["profile_correlation"]
        + config.label_weight * components["labels"]
        + config.boundary_confidence_weight
        * components["boundary_confidence"]
    ) / config.weight_sum
    return components, min(1.0, max(0.0, confidence)), reversed_profile


def _hypothesis_id(
    source_fragment_id: str,
    source_edge_id: str,
    target_fragment_id: str,
    target_edge_id: str,
) -> str:
    identity = "\x1f".join(
        (
            source_fragment_id,
            source_edge_id,
            target_fragment_id,
            target_edge_id,
        )
    )
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]
    return f"match-{digest}"


def _candidate(
    source_fragment: MapFragment,
    source: BoundarySignature,
    target_fragment: MapFragment,
    target: BoundarySignature,
    config: MatchingConfig,
) -> MatchHypothesis:
    components, confidence, reversed_profile = score_boundaries(
        source, target, config
    )
    return MatchHypothesis(
        id=_hypothesis_id(
            source_fragment.id,
            source.edge_id,
            target_fragment.id,
            target.edge_id,
        ),
        source_fragment_id=source_fragment.id,
        source_edge_id=source.edge_id,
        target_fragment_id=target_fragment.id,
        target_edge_id=target.edge_id,
        transform=relative_transform(
            source_fragment, source, target_fragment, target
        ),
        component_scores=components,
        evidence={
            "source_edge_key": [source.fragment_id, source.edge_id],
            "target_edge_key": [target.fragment_id, target.edge_id],
            "source_side": source.side,
            "target_side": target.side,
            "profile_samples": config.sample_count,
            "target_profile_reversed": reversed_profile,
            "matcher": "geoweave-boundary-v1",
        },
        confidence=confidence,
    )


def _validate_fragments(fragments: Iterable[MapFragment]) -> list[MapFragment]:
    fragment_list = list(fragments)
    fragment_ids = [fragment.id for fragment in fragment_list]
    if len(fragment_ids) != len(set(fragment_ids)):
        raise ValueError("fragment IDs must be unique")
    return sorted(fragment_list, key=lambda fragment: fragment.id)


def generate_hypotheses(
    fragments: Iterable[MapFragment],
    config: MatchingConfig = MatchingConfig(),
) -> list[MatchHypothesis]:
    """Generate explainable candidate seams with mutual top-k pruning.

    Only opposite cardinal sides from distinct fragments are compared.
    Candidate identities include both the fragment and local boundary IDs.
    The result ordering is stable across input permutations.
    """

    if not isinstance(config, MatchingConfig):
        raise TypeError("config must be a MatchingConfig")
    fragment_list = _validate_fragments(fragments)
    candidates: list[MatchHypothesis] = []
    for source_index, source_fragment in enumerate(fragment_list):
        source_boundaries = sorted(
            source_fragment.boundaries, key=lambda boundary: boundary.key
        )
        for target_fragment in fragment_list[source_index + 1 :]:
            if (
                config.require_same_crs
                and source_fragment.crs != target_fragment.crs
            ):
                continue
            target_boundaries = sorted(
                target_fragment.boundaries, key=lambda boundary: boundary.key
            )
            for source in source_boundaries:
                for target in target_boundaries:
                    if not sides_are_compatible(source.side, target.side):
                        continue
                    hypothesis = _candidate(
                        source_fragment,
                        source,
                        target_fragment,
                        target,
                        config,
                    )
                    if hypothesis.confidence >= config.min_confidence:
                        candidates.append(hypothesis)

    candidates.sort(key=lambda item: (-item.confidence, item.id))
    rankings: dict[EdgeKey, list[int]] = defaultdict(list)
    for index, hypothesis in enumerate(candidates):
        rankings[hypothesis.source_edge_key].append(index)
        rankings[hypothesis.target_edge_key].append(index)
    top_by_edge = {
        key: set(indices[: config.top_k_per_edge])
        for key, indices in rankings.items()
    }

    retained: list[MatchHypothesis] = []
    for index, hypothesis in enumerate(candidates):
        source_top = index in top_by_edge[hypothesis.source_edge_key]
        target_top = index in top_by_edge[hypothesis.target_edge_key]
        if (
            source_top and target_top
            if config.mutual_top_k
            else source_top or target_top
        ):
            retained.append(hypothesis)
    return retained


__all__ = [
    "MatchingConfig",
    "generate_hypotheses",
    "score_boundaries",
]
