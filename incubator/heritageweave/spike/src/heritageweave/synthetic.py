"""Deterministic 4x3 synthetic archival-fragment observations.

The generator follows ``fixtures/synthetic`` but materializes only factual
geometry and feature observations in memory.  It does not generate raster
bytes and the matcher never receives the returned ground truth.
"""

from __future__ import annotations

import hashlib
import math

from .models import (
    EvidenceChannel,
    Fragment,
    GroundTruth,
    Homography,
    InterfaceObservation,
    Keypoint,
    Placement,
    Point2D,
    SyntheticDataset,
    unavailable_channel,
)


DATASET_ID = "heritageweave-synthetic-grid-4x3-v1"
GENERATOR_ID = "heritageweave.synthetic-grid"
GENERATOR_VERSION = "0.1.0"
SEED = 20260724
ROWS = 3
COLUMNS = 4
LOGICAL_CELL_PX = 400.0
OBSERVATION_CONTEXT_PX = 32.0
OUTPUT_SIZE_PX = 464.0
CONTOUR_SAMPLES_PER_INTERFACE = 9
KEYPOINTS_PER_INTERNAL_INTERFACE = 8

_INTERFACE_CODES = {
    "north": "i01",
    "east": "i02",
    "south": "i03",
    "west": "i04",
}
_INTERFACE_ORDER = ("north", "east", "south", "west")


def _fragment_id(row: int, column: int) -> str:
    return f"fragment:r{row}c{column}"


def _interface_id(row: int, column: int, name: str) -> str:
    return f"interface:r{row}c{column}:{_INTERFACE_CODES[name]}"


def _digest_values(key: str, count: int) -> tuple[float, ...]:
    values: list[float] = []
    block = 0
    while len(values) < count:
        digest = hashlib.sha256(
            f"{SEED}:{key}:{block}".encode("utf-8")
        ).digest()
        values.extend((byte / 127.5) - 1.0 for byte in digest)
        block += 1
    return tuple(values[:count])


def _descriptor(key: str, observation_id: str) -> tuple[float, ...]:
    base = _digest_values(f"descriptor:{key}", 16)
    noise = _digest_values(f"descriptor-noise:{observation_id}", 16)
    values = [left + right * 0.0005 for left, right in zip(base, noise)]
    length = math.sqrt(sum(value * value for value in values))
    return tuple(value / length for value in values)


def _seam_jitter(key: str, t: float) -> float:
    controls = _digest_values(f"contour:{key}", 3)
    envelope = math.sin(math.pi * t)
    return envelope * (
        5.5 * controls[0] * math.sin(2.0 * math.pi * t)
        + 3.5 * controls[1] * math.sin(3.0 * math.pi * t)
        + 2.0 * controls[2] * math.sin(5.0 * math.pi * t)
    )


def _horizontal_curve(boundary_row: int, column: int) -> tuple[Point2D, ...]:
    key = f"horizontal:{boundary_row}:{column}"
    start_x = (column - 1) * LOGICAL_CELL_PX
    y = boundary_row * LOGICAL_CELL_PX
    return tuple(
        Point2D(
            start_x + LOGICAL_CELL_PX * index / (CONTOUR_SAMPLES_PER_INTERFACE - 1),
            y + _seam_jitter(key, index / (CONTOUR_SAMPLES_PER_INTERFACE - 1)),
        )
        for index in range(CONTOUR_SAMPLES_PER_INTERFACE)
    )


def _vertical_curve(boundary_column: int, row: int) -> tuple[Point2D, ...]:
    key = f"vertical:{boundary_column}:{row}"
    x = boundary_column * LOGICAL_CELL_PX
    start_y = (row - 1) * LOGICAL_CELL_PX
    return tuple(
        Point2D(
            x + _seam_jitter(key, index / (CONTOUR_SAMPLES_PER_INTERFACE - 1)),
            start_y + LOGICAL_CELL_PX * index / (CONTOUR_SAMPLES_PER_INTERFACE - 1),
        )
        for index in range(CONTOUR_SAMPLES_PER_INTERFACE)
    )


def _global_interface_points(
    row: int, column: int, name: str
) -> tuple[Point2D, ...]:
    if name == "north":
        return _horizontal_curve(row - 1, column)
    if name == "east":
        return _vertical_curve(column, row)
    if name == "south":
        return tuple(reversed(_horizontal_curve(row, column)))
    if name == "west":
        return tuple(reversed(_vertical_curve(column - 1, row)))
    raise ValueError(f"unknown interface name: {name!r}")


def _canvas_origin(row: int, column: int) -> Point2D:
    return Point2D(
        -OBSERVATION_CONTEXT_PX + LOGICAL_CELL_PX * (column - 1),
        -OBSERVATION_CONTEXT_PX + LOGICAL_CELL_PX * (row - 1),
    )


def _to_local(points: tuple[Point2D, ...], origin: Point2D) -> tuple[Point2D, ...]:
    return tuple(Point2D(point.x - origin.x, point.y - origin.y) for point in points)


def _seam_for_interface(
    row: int, column: int, name: str
) -> tuple[str, str] | None:
    if name == "north" and row > 1:
        return (
            f"seam:r{row - 1}c{column}-south--r{row}c{column}-north",
            "horizontal",
        )
    if name == "east" and column < COLUMNS:
        return (
            f"seam:r{row}c{column}-east--r{row}c{column + 1}-west",
            "vertical",
        )
    if name == "south" and row < ROWS:
        return (
            f"seam:r{row}c{column}-south--r{row + 1}c{column}-north",
            "horizontal",
        )
    if name == "west" and column > 1:
        return (
            f"seam:r{row}c{column - 1}-east--r{row}c{column}-west",
            "vertical",
        )
    return None


def _global_seam_keypoints(
    seam_id: str, orientation: str
) -> tuple[Point2D, ...]:
    parts = seam_id.removeprefix("seam:").split("--")
    first = parts[0]
    cell = first.split("-")[0]
    row_text, column_text = cell.split("c")
    row = int(row_text.removeprefix("r"))
    column = int(column_text)
    positions = (0.12, 0.23, 0.34, 0.45, 0.56, 0.67, 0.78, 0.88)
    normal_offsets = (-18.0, 12.0, -8.0, 18.0, -14.0, 8.0, -4.0, 15.0)
    points: list[Point2D] = []
    if orientation == "vertical":
        seam_x = column * LOGICAL_CELL_PX
        start_y = (row - 1) * LOGICAL_CELL_PX
        for position, offset in zip(positions, normal_offsets):
            points.append(
                Point2D(
                    seam_x + offset,
                    start_y + position * LOGICAL_CELL_PX,
                )
            )
    else:
        seam_y = row * LOGICAL_CELL_PX
        start_x = (column - 1) * LOGICAL_CELL_PX
        for position, offset in zip(positions, normal_offsets):
            points.append(
                Point2D(
                    start_x + position * LOGICAL_CELL_PX,
                    seam_y + offset,
                )
            )
    return tuple(points)


def _interface_keypoints(
    row: int,
    column: int,
    name: str,
    origin: Point2D,
) -> tuple[Keypoint, ...]:
    seam = _seam_for_interface(row, column, name)
    if seam is None:
        return ()
    seam_id, orientation = seam
    interface_id = _interface_id(row, column, name)
    result: list[Keypoint] = []
    for index, global_point in enumerate(
        _global_seam_keypoints(seam_id, orientation), start=1
    ):
        keypoint_id = f"kp:{interface_id}:{index:02d}"
        result.append(
            Keypoint(
                id=keypoint_id,
                point=Point2D(
                    global_point.x - origin.x,
                    global_point.y - origin.y,
                ),
                descriptor=_descriptor(
                    f"{seam_id}:{index:02d}", keypoint_id
                ),
                interface_id=interface_id,
            )
        )
    return tuple(result)


def _observation_fingerprint(
    fragment_id: str,
    contour: tuple[Point2D, ...],
    keypoints: tuple[Keypoint, ...],
) -> str:
    fields = [fragment_id]
    fields.extend(f"{point.x:.9f},{point.y:.9f}" for point in contour)
    for keypoint in keypoints:
        fields.append(keypoint.id)
        fields.append(f"{keypoint.point.x:.9f},{keypoint.point.y:.9f}")
        fields.extend(f"{value:.12f}" for value in keypoint.descriptor)
    return "sha256:" + hashlib.sha256("\x1f".join(fields).encode("utf-8")).hexdigest()


def _make_fragment(row: int, column: int) -> Fragment:
    fragment_id = _fragment_id(row, column)
    origin = _canvas_origin(row, column)
    interface_curves = {
        name: _to_local(_global_interface_points(row, column, name), origin)
        for name in _INTERFACE_ORDER
    }
    keypoints_by_name = {
        name: _interface_keypoints(row, column, name, origin)
        for name in _INTERFACE_ORDER
    }
    keypoints = tuple(
        keypoint
        for name in _INTERFACE_ORDER
        for keypoint in keypoints_by_name[name]
    )
    interfaces = tuple(
        InterfaceObservation(
            id=_interface_id(row, column, name),
            name=name,
            contour=interface_curves[name],
            keypoint_ids=tuple(
                item.id for item in keypoints_by_name[name]
            ),
        )
        for name in _INTERFACE_ORDER
    )
    contour = tuple(
        point
        for name in _INTERFACE_ORDER
        for point in interface_curves[name][:-1]
    )
    channels = {
        "geometry": EvidenceChannel(
            status="available",
            details={
                "method": "complementary-jittered-seam-v1",
                "contour_point_count": len(contour),
            },
        ),
        "keypoints": EvidenceChannel(
            status="available",
            details={
                "method": "deterministic-synthetic-descriptor-v1",
                "keypoint_count": len(keypoints),
                "descriptor_dimensions": 16,
            },
        ),
        "material": unavailable_channel(
            "synthetic spike does not model fibres or substrate"
        ),
        "ink": unavailable_channel(
            "synthetic spike does not model ink chemistry"
        ),
        "text": unavailable_channel(
            "synthetic spike does not run OCR or reading-order analysis"
        ),
    }
    fingerprint = _observation_fingerprint(fragment_id, contour, keypoints)
    return Fragment(
        id=fragment_id,
        width=OUTPUT_SIZE_PX,
        height=OUTPUT_SIZE_PX,
        source_uri=(
            f"fixture://{DATASET_ID}/generated/fragments/"
            f"fragment-r{row}c{column}.png"
        ),
        contour=contour,
        keypoints=keypoints,
        interfaces=interfaces,
        channels=channels,
        provenance={
            "dataset_id": DATASET_ID,
            "generator_id": GENERATOR_ID,
            "generator_version": GENERATOR_VERSION,
            "seed": SEED,
            "kind": "synthetic-archival-fragment-observation",
            "row": row,
            "column": column,
            "logical_cell_px": LOGICAL_CELL_PX,
            "observation_context_px": OBSERVATION_CONTEXT_PX,
            "observation_fingerprint": fingerprint,
            "raster_materialization": "not-generated",
            "license": "generated-test-fixture",
        },
    )


def _ground_truth() -> GroundTruth:
    placements: dict[str, Placement] = {}
    for row in range(1, ROWS + 1):
        for column in range(1, COLUMNS + 1):
            fragment_id = _fragment_id(row, column)
            origin = _canvas_origin(row, column)
            placements[fragment_id] = Placement(
                fragment_id=fragment_id,
                homography=Homography(
                    (
                        1.0,
                        0.0,
                        origin.x,
                        0.0,
                        1.0,
                        origin.y,
                        0.0,
                        0.0,
                        1.0,
                    )
                ),
            )
    adjacencies: set[tuple[str, str]] = set()
    seams: dict[str, tuple[str, str]] = {}
    for row in range(1, ROWS + 1):
        for column in range(1, COLUMNS + 1):
            if column < COLUMNS:
                left = _fragment_id(row, column)
                right = _fragment_id(row, column + 1)
                adjacencies.add((left, right))
                seam_id = (
                    f"seam:r{row}c{column}-east--"
                    f"r{row}c{column + 1}-west"
                )
                seams[seam_id] = (
                    _interface_id(row, column, "east"),
                    _interface_id(row, column + 1, "west"),
                )
            if row < ROWS:
                top = _fragment_id(row, column)
                bottom = _fragment_id(row + 1, column)
                adjacencies.add((top, bottom))
                seam_id = (
                    f"seam:r{row}c{column}-south--"
                    f"r{row + 1}c{column}-north"
                )
                seams[seam_id] = (
                    _interface_id(row, column, "south"),
                    _interface_id(row + 1, column, "north"),
                )
    return GroundTruth(
        placements=placements,
        adjacencies=frozenset(adjacencies),
        seams=seams,
    )


def make_synthetic_dataset() -> SyntheticDataset:
    """Return the deterministic dataset aligned with the checked-in blueprint."""

    fragments = tuple(
        _make_fragment(row, column)
        for row in range(1, ROWS + 1)
        for column in range(1, COLUMNS + 1)
    )
    return SyntheticDataset(
        id=DATASET_ID,
        fragments=fragments,
        ground_truth=_ground_truth(),
    )


def make_synthetic_fragments() -> tuple[Fragment, ...]:
    """Convenience view that cannot expose ground truth to a matcher."""

    return make_synthetic_dataset().fragments


__all__ = [
    "COLUMNS",
    "CONTOUR_SAMPLES_PER_INTERFACE",
    "DATASET_ID",
    "GENERATOR_ID",
    "GENERATOR_VERSION",
    "KEYPOINTS_PER_INTERNAL_INTERFACE",
    "LOGICAL_CELL_PX",
    "OBSERVATION_CONTEXT_PX",
    "OUTPUT_SIZE_PX",
    "ROWS",
    "SEED",
    "make_synthetic_dataset",
    "make_synthetic_fragments",
]