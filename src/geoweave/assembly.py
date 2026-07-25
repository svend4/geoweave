"""Deterministic greedy graph assembly and lightweight verification."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
import math
from collections.abc import Iterable, Mapping
from typing import Any

from .geometry import (
    compose_transforms,
    inverse_transform,
    transform_point,
)
from .models import MapFragment, MatchHypothesis, Placement, Transform


@dataclass(frozen=True, slots=True)
class AssemblyResult:
    """Placed fragments, selected seams, alternatives, and QA measurements."""

    placements: dict[str, Placement]
    accepted_hypotheses: tuple[MatchHypothesis, ...]
    alternatives: tuple[MatchHypothesis, ...]
    verification: dict[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(self, "placements", dict(self.placements))
        object.__setattr__(
            self, "accepted_hypotheses", tuple(self.accepted_hypotheses)
        )
        object.__setattr__(self, "alternatives", tuple(self.alternatives))
        object.__setattr__(self, "verification", deepcopy(self.verification))


def _validate_confidence(value: float) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or not 0.0 <= float(value) <= 1.0
    ):
        raise ValueError("min_confidence must be between 0 and 1")
    return float(value)


def _validate_inputs(
    fragments: Iterable[MapFragment],
    hypotheses: Iterable[MatchHypothesis],
) -> tuple[dict[str, MapFragment], list[MatchHypothesis]]:
    fragment_list = list(fragments)
    fragment_by_id = {fragment.id: fragment for fragment in fragment_list}
    if len(fragment_by_id) != len(fragment_list):
        raise ValueError("fragment IDs must be unique")

    boundary_keys = {
        boundary.key
        for fragment in fragment_list
        for boundary in fragment.boundaries
    }
    hypothesis_list = list(hypotheses)
    hypothesis_ids = [hypothesis.id for hypothesis in hypothesis_list]
    if len(hypothesis_ids) != len(set(hypothesis_ids)):
        raise ValueError("hypothesis IDs must be unique")
    for hypothesis in hypothesis_list:
        if hypothesis.source_fragment_id not in fragment_by_id:
            raise ValueError(
                f"unknown source fragment: {hypothesis.source_fragment_id!r}"
            )
        if hypothesis.target_fragment_id not in fragment_by_id:
            raise ValueError(
                f"unknown target fragment: {hypothesis.target_fragment_id!r}"
            )
        if hypothesis.source_edge_key not in boundary_keys:
            raise ValueError(
                f"unknown source boundary: {hypothesis.source_edge_key!r}"
            )
        if hypothesis.target_edge_key not in boundary_keys:
            raise ValueError(
                f"unknown target boundary: {hypothesis.target_edge_key!r}"
            )
    hypothesis_list.sort(key=lambda item: (-item.confidence, item.id))
    return fragment_by_id, hypothesis_list


def _with_assembly_status(
    hypothesis: MatchHypothesis,
    *,
    accepted: bool,
    reason: str,
) -> MatchHypothesis:
    evidence = dict(hypothesis.evidence)
    evidence["assembly_status"] = "accepted" if accepted else "alternative"
    evidence["assembly_reason"] = reason
    return replace(
        hypothesis,
        evidence=evidence,
        accepted=accepted,
    )


def _place_from_hypothesis(
    hypothesis: MatchHypothesis,
    placements: Mapping[str, Placement],
) -> Placement:
    source = placements.get(hypothesis.source_fragment_id)
    target = placements.get(hypothesis.target_fragment_id)
    if (source is None) == (target is None):
        raise ValueError("exactly one hypothesis endpoint must already be placed")
    if source is not None:
        return Placement(
            fragment_id=hypothesis.target_fragment_id,
            transform=compose_transforms(
                source.transform, hypothesis.transform
            ),
            confidence=min(source.confidence, hypothesis.confidence),
        )
    assert target is not None
    return Placement(
        fragment_id=hypothesis.source_fragment_id,
        transform=compose_transforms(
            target.transform, inverse_transform(hypothesis.transform)
        ),
        confidence=min(target.confidence, hypothesis.confidence),
    )


def _fragment_bbox(
    fragment: MapFragment, placement: Placement
) -> tuple[float, float, float, float]:
    corners = (
        (0.0, 0.0),
        (fragment.width, 0.0),
        (fragment.width, fragment.height),
        (0.0, fragment.height),
    )
    transformed = tuple(
        transform_point(placement.transform, corner) for corner in corners
    )
    xs = tuple(point[0] for point in transformed)
    ys = tuple(point[1] for point in transformed)
    return min(xs), min(ys), max(xs), max(ys)


def _rectangle_union_area(
    boxes: Iterable[tuple[float, float, float, float]]
) -> float:
    rectangles = tuple(boxes)
    if not rectangles:
        return 0.0
    x_values = sorted(
        {coordinate for box in rectangles for coordinate in (box[0], box[2])}
    )
    area = 0.0
    for left, right in zip(x_values, x_values[1:]):
        if right <= left:
            continue
        intervals = sorted(
            (box[1], box[3])
            for box in rectangles
            if box[0] < right and box[2] > left
        )
        if not intervals:
            continue
        covered_y = 0.0
        interval_start, interval_end = intervals[0]
        for start, end in intervals[1:]:
            if start <= interval_end:
                interval_end = max(interval_end, end)
            else:
                covered_y += interval_end - interval_start
                interval_start, interval_end = start, end
        covered_y += interval_end - interval_start
        area += (right - left) * covered_y
    return area


def verify_assembly(
    fragments: Iterable[MapFragment],
    placements: Mapping[str, Placement],
) -> dict[str, Any]:
    """Measure AABB overlaps, enclosure gaps, coverage, and confidence.

    The gap metric is explicitly axis-aligned and is intended as a smoke test
    for the rectangular MVP.  It is not a substitute for polygon topology
    validation in a production GIS pipeline.
    """

    fragment_list = sorted(fragments, key=lambda fragment: fragment.id)
    fragment_by_id = {fragment.id: fragment for fragment in fragment_list}
    unknown = sorted(set(placements) - set(fragment_by_id))
    if unknown:
        raise ValueError(f"placements contain unknown fragments: {unknown!r}")

    boxes = {
        fragment_id: _fragment_bbox(fragment_by_id[fragment_id], placement)
        for fragment_id, placement in sorted(placements.items())
    }
    overlaps: list[dict[str, Any]] = []
    box_items = list(boxes.items())
    tolerance = 1e-9
    for index, (left_id, left_box) in enumerate(box_items):
        for right_id, right_box in box_items[index + 1 :]:
            overlap_width = max(
                0.0, min(left_box[2], right_box[2]) - max(left_box[0], right_box[0])
            )
            overlap_height = max(
                0.0, min(left_box[3], right_box[3]) - max(left_box[1], right_box[1])
            )
            overlap_area = overlap_width * overlap_height
            if overlap_area > tolerance:
                overlaps.append(
                    {
                        "fragment_a": left_id,
                        "fragment_b": right_id,
                        "area": overlap_area,
                    }
                )

    union_area = _rectangle_union_area(boxes.values())
    if boxes:
        enclosure = (
            min(box[0] for box in boxes.values()),
            min(box[1] for box in boxes.values()),
            max(box[2] for box in boxes.values()),
            max(box[3] for box in boxes.values()),
        )
        enclosure_area = max(0.0, enclosure[2] - enclosure[0]) * max(
            0.0, enclosure[3] - enclosure[1]
        )
    else:
        enclosure = None
        enclosure_area = 0.0
    gap_area = max(0.0, enclosure_area - union_area)
    unplaced = sorted(set(fragment_by_id) - set(placements))
    mean_confidence = (
        sum(placement.confidence for placement in placements.values())
        / len(placements)
        if placements
        else 0.0
    )
    return {
        "valid": not unplaced and not overlaps,
        "fragment_count": len(fragment_by_id),
        "placed_count": len(placements),
        "unplaced": unplaced,
        "overlaps": overlaps,
        "overlap_area": sum(item["area"] for item in overlaps),
        "gaps": {
            "axis_aligned_area": gap_area,
            "enclosure_ratio": (
                gap_area / enclosure_area if enclosure_area > 0.0 else 0.0
            ),
        },
        "coverage": {
            "union_area": union_area,
            "enclosure_area": enclosure_area,
            "enclosure": list(enclosure) if enclosure is not None else None,
        },
        "mean_confidence": mean_confidence,
    }


def assemble_fragments(
    fragments: Iterable[MapFragment],
    hypotheses: Iterable[MatchHypothesis],
    anchor_id: str | None = None,
    min_confidence: float = 0.70,
) -> AssemblyResult:
    """Assemble the maximum-confidence graph reachable from an anchor.

    The procedure is a deterministic, maximum-edge variant of Prim's greedy
    traversal.  A boundary can participate in at most one accepted seam.
    Every non-selected hypothesis is retained as an explainable alternative.
    """

    threshold = _validate_confidence(min_confidence)
    fragment_by_id, candidate_list = _validate_inputs(fragments, hypotheses)
    if not fragment_by_id:
        return AssemblyResult(
            placements={},
            accepted_hypotheses=(),
            alternatives=tuple(
                _with_assembly_status(
                    hypothesis,
                    accepted=False,
                    reason="no_fragments",
                )
                for hypothesis in candidate_list
            ),
            verification=verify_assembly((), {}),
        )

    if anchor_id is None:
        anchor_id = min(fragment_by_id)
    if anchor_id not in fragment_by_id:
        raise ValueError(f"unknown anchor fragment: {anchor_id!r}")

    placements: dict[str, Placement] = {
        anchor_id: Placement(
            fragment_id=anchor_id,
            transform=Transform(dx=0.0, dy=0.0),
            confidence=1.0,
        )
    }
    accepted: list[MatchHypothesis] = []
    accepted_ids: set[str] = set()
    used_edges: set[tuple[str, str]] = set()

    while True:
        selected: MatchHypothesis | None = None
        for hypothesis in candidate_list:
            if hypothesis.id in accepted_ids or hypothesis.confidence < threshold:
                continue
            source_placed = hypothesis.source_fragment_id in placements
            target_placed = hypothesis.target_fragment_id in placements
            if source_placed == target_placed:
                continue
            if (
                hypothesis.source_edge_key in used_edges
                or hypothesis.target_edge_key in used_edges
            ):
                continue
            selected = hypothesis
            break
        if selected is None:
            break

        placement = _place_from_hypothesis(selected, placements)
        placements[placement.fragment_id] = placement
        used_edges.add(selected.source_edge_key)
        used_edges.add(selected.target_edge_key)
        accepted_ids.add(selected.id)
        accepted.append(
            _with_assembly_status(
                selected,
                accepted=True,
                reason="highest_confidence_reachable_seam",
            )
        )

    alternatives: list[MatchHypothesis] = []
    for hypothesis in candidate_list:
        if hypothesis.id in accepted_ids:
            continue
        if hypothesis.confidence < threshold:
            reason = "below_confidence_threshold"
        elif (
            hypothesis.source_edge_key in used_edges
            or hypothesis.target_edge_key in used_edges
        ):
            reason = "boundary_already_used"
        elif (
            hypothesis.source_fragment_id in placements
            and hypothesis.target_fragment_id in placements
        ):
            reason = "cycle_or_conflicting_alternative"
        else:
            reason = "not_reachable_from_anchor"
        alternatives.append(
            _with_assembly_status(
                hypothesis,
                accepted=False,
                reason=reason,
            )
        )

    ordered_placements = {
        fragment_id: placements[fragment_id] for fragment_id in sorted(placements)
    }
    return AssemblyResult(
        placements=ordered_placements,
        accepted_hypotheses=tuple(accepted),
        alternatives=tuple(alternatives),
        verification=verify_assembly(
            fragment_by_id.values(), ordered_placements
        ),
    )


__all__ = [
    "AssemblyResult",
    "assemble_fragments",
    "verify_assembly",
]
