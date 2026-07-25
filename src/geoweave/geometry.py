"""Small, dependency-free geometry and similarity primitives.

The MVP intentionally keeps these operations explicit.  They are sufficient
for the synthetic axis-aligned demo and make the boundary matching behaviour
easy to test.  A production raster pipeline can replace them with GDAL/PROJ
and robust image registration without changing the public domain models.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

from .models import (
    BoundarySignature,
    EdgeKey,
    MapFragment,
    Transform,
    edge_key,
)


_SIDE_ALIASES = {
    "top": "top",
    "north": "top",
    "right": "right",
    "east": "right",
    "bottom": "bottom",
    "south": "bottom",
    "left": "left",
    "west": "left",
}
_OPPOSITE_SIDES = {
    ("top", "bottom"),
    ("bottom", "top"),
    ("left", "right"),
    ("right", "left"),
}


def composite_edge_key(fragment_id: str, edge_id: str) -> EdgeKey:
    """Return a globally unambiguous boundary identity.

    Boundary IDs are deliberately allowed to be local (for example,
    ``edge-left`` on every fragment).  Algorithms must therefore never index
    boundaries by ``edge_id`` alone.
    """

    return edge_key(fragment_id, edge_id)


def normalize_side(side: str) -> str:
    """Return a canonical cardinal side name.

    The aliases are useful when importing data whose boundaries use compass
    directions.  Unsupported sides are rejected instead of being silently
    treated as compatible.
    """

    if not isinstance(side, str):
        raise ValueError("side must be a string")
    normalized = _SIDE_ALIASES.get(side.strip().casefold())
    if normalized is None:
        raise ValueError(f"unsupported boundary side: {side!r}")
    return normalized


def sides_are_compatible(source_side: str, target_side: str) -> bool:
    """Return whether two boundary sides may face each other."""

    try:
        pair = (normalize_side(source_side), normalize_side(target_side))
    except ValueError:
        return False
    return pair in _OPPOSITE_SIDES


def _finite_profile(profile: Iterable[float]) -> tuple[float, ...]:
    values = tuple(float(value) for value in profile)
    if not values:
        raise ValueError("profile must contain at least one sample")
    if not all(math.isfinite(value) for value in values):
        raise ValueError("profile samples must be finite")
    return values


def resample_profile(
    profile: Sequence[float] | Iterable[float], sample_count: int
) -> tuple[float, ...]:
    """Linearly resample a one-dimensional boundary profile.

    Both endpoints are preserved.  A one-sample input is repeated, while a
    one-sample output is the first input value.  The behaviour is deterministic
    and uses no numerical dependencies beyond :mod:`math`.
    """

    if (
        isinstance(sample_count, bool)
        or not isinstance(sample_count, int)
        or sample_count <= 0
    ):
        raise ValueError("sample_count must be a positive integer")
    values = _finite_profile(profile)
    if sample_count == 1:
        return (values[0],)
    if len(values) == 1:
        return (values[0],) * sample_count
    if sample_count == len(values):
        return values

    source_last = len(values) - 1
    target_last = sample_count - 1
    result: list[float] = []
    for index in range(sample_count):
        position = index * source_last / target_last
        lower = int(math.floor(position))
        upper = min(source_last, lower + 1)
        fraction = position - lower
        result.append(values[lower] * (1.0 - fraction) + values[upper] * fraction)
    return tuple(result)


def _paired_profiles(
    left: Sequence[float] | Iterable[float],
    right: Sequence[float] | Iterable[float],
    sample_count: int | None,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    left_values = _finite_profile(left)
    right_values = _finite_profile(right)
    if sample_count is None:
        sample_count = max(len(left_values), len(right_values))
    return (
        resample_profile(left_values, sample_count),
        resample_profile(right_values, sample_count),
    )


def normalized_rmse(
    left: Sequence[float] | Iterable[float],
    right: Sequence[float] | Iterable[float],
    sample_count: int | None = None,
) -> float:
    """Return a range-normalized RMSE distance in ``[0, 1]``.

    Zero means identical profiles.  Normalizing by the pooled value range makes
    the distance comparable across profiles while retaining absolute contour
    offsets as evidence.  Correlation, exposed separately, captures shape that
    is invariant to offset and scale.
    """

    left_values, right_values = _paired_profiles(left, right, sample_count)
    squared_error = sum(
        (left_value - right_value) ** 2
        for left_value, right_value in zip(left_values, right_values)
    )
    rmse = math.sqrt(squared_error / len(left_values))
    pooled = left_values + right_values
    value_range = max(pooled) - min(pooled)
    if value_range <= 1e-15:
        return 0.0
    return min(1.0, max(0.0, rmse / value_range))


def profile_correlation(
    left: Sequence[float] | Iterable[float],
    right: Sequence[float] | Iterable[float],
    sample_count: int | None = None,
) -> float:
    """Return the Pearson correlation of two profiles in ``[-1, 1]``."""

    left_values, right_values = _paired_profiles(left, right, sample_count)
    left_mean = sum(left_values) / len(left_values)
    right_mean = sum(right_values) / len(right_values)
    left_centered = tuple(value - left_mean for value in left_values)
    right_centered = tuple(value - right_mean for value in right_values)
    numerator = sum(
        left_value * right_value
        for left_value, right_value in zip(left_centered, right_centered)
    )
    left_energy = sum(value**2 for value in left_centered)
    right_energy = sum(value**2 for value in right_centered)
    denominator = math.sqrt(left_energy * right_energy)
    if denominator <= 1e-15:
        if all(
            abs(left_value - right_value) <= 1e-12
            for left_value, right_value in zip(left_values, right_values)
        ):
            return 1.0
        return 0.0
    return min(1.0, max(-1.0, numerator / denominator))


def correlation_similarity(
    left: Sequence[float] | Iterable[float],
    right: Sequence[float] | Iterable[float],
    sample_count: int | None = None,
) -> float:
    """Map :func:`profile_correlation` onto a similarity in ``[0, 1]``."""

    return (profile_correlation(left, right, sample_count) + 1.0) / 2.0


def label_jaccard(
    left: Iterable[str],
    right: Iterable[str],
) -> float:
    """Return a case-insensitive Jaccard score for non-empty labels."""

    left_labels = {
        label.strip().casefold()
        for label in left
        if isinstance(label, str) and label.strip()
    }
    right_labels = {
        label.strip().casefold()
        for label in right
        if isinstance(label, str) and label.strip()
    }
    union = left_labels | right_labels
    if not union:
        return 0.0
    return len(left_labels & right_labels) / len(union)


def relative_transform(
    source_fragment: MapFragment,
    source_boundary: BoundarySignature,
    target_fragment: MapFragment,
    target_boundary: BoundarySignature,
) -> Transform:
    """Place ``target_fragment`` relative to ``source_fragment``.

    Coordinates use the common image/map convention used by the demo: ``x``
    grows rightward and ``y`` downward.  The returned transform maps the target
    fragment's local coordinates into the source fragment's coordinate frame.
    """

    if source_boundary.fragment_id != source_fragment.id:
        raise ValueError("source boundary does not belong to source fragment")
    if target_boundary.fragment_id != target_fragment.id:
        raise ValueError("target boundary does not belong to target fragment")
    source_side = normalize_side(source_boundary.side)
    target_side = normalize_side(target_boundary.side)
    if (source_side, target_side) not in _OPPOSITE_SIDES:
        raise ValueError(
            f"incompatible boundary sides: {source_side!r}, {target_side!r}"
        )

    if source_side == "right":
        return Transform(dx=source_fragment.width, dy=0.0)
    if source_side == "left":
        return Transform(dx=-target_fragment.width, dy=0.0)
    if source_side == "bottom":
        return Transform(dx=0.0, dy=source_fragment.height)
    return Transform(dx=0.0, dy=-target_fragment.height)


def compose_transforms(outer: Transform, inner: Transform) -> Transform:
    """Compose affine similarity transforms as ``outer(inner(point))``."""

    angle = math.radians(outer.rotation_deg)
    cosine = math.cos(angle)
    sine = math.sin(angle)
    inner_dx = outer.scale * (
        cosine * inner.dx - sine * inner.dy
    )
    inner_dy = outer.scale * (
        sine * inner.dx + cosine * inner.dy
    )
    return Transform(
        dx=outer.dx + inner_dx,
        dy=outer.dy + inner_dy,
        rotation_deg=outer.rotation_deg + inner.rotation_deg,
        scale=outer.scale * inner.scale,
    )


def inverse_transform(transform: Transform) -> Transform:
    """Return the inverse of a similarity transform."""

    inverse_scale = 1.0 / transform.scale
    angle = math.radians(-transform.rotation_deg)
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return Transform(
        dx=-inverse_scale * (
            cosine * transform.dx - sine * transform.dy
        ),
        dy=-inverse_scale * (
            sine * transform.dx + cosine * transform.dy
        ),
        rotation_deg=-transform.rotation_deg,
        scale=inverse_scale,
    )


def transform_point(
    transform: Transform, point: tuple[float, float]
) -> tuple[float, float]:
    """Apply a similarity transform to a two-dimensional point."""

    angle = math.radians(transform.rotation_deg)
    cosine = math.cos(angle)
    sine = math.sin(angle)
    x, y = point
    return (
        transform.dx + transform.scale * (cosine * x - sine * y),
        transform.dy + transform.scale * (sine * x + cosine * y),
    )


__all__ = [
    "composite_edge_key",
    "compose_transforms",
    "correlation_similarity",
    "inverse_transform",
    "label_jaccard",
    "normalize_side",
    "normalized_rmse",
    "profile_correlation",
    "relative_transform",
    "resample_profile",
    "sides_are_compatible",
    "transform_point",
]
