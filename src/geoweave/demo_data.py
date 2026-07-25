"""Deterministic synthetic evidence-map fragments.

The demo is deliberately vector-like. It gives the matching and versioning
pipeline a known ground truth without pretending to validate real raster-map
reconstruction.
"""

from __future__ import annotations

import hashlib
import math
import random
from typing import Any

from .models import BoundarySignature, MapFragment


DEMO_CRS = "EPSG:3857"
TILE_WIDTH = 240.0
TILE_HEIGHT = 180.0
GRID_WIDTH = 3
GRID_HEIGHT = 2


def _profile(key: str, samples: int = 32) -> tuple[float, ...]:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    seed = int.from_bytes(digest[:8], "big")
    rng = random.Random(seed)
    phase = rng.random() * math.tau
    frequency = rng.choice((1.0, 1.5, 2.0, 2.5))
    values: list[float] = []
    for index in range(samples):
        t = index / max(1, samples - 1)
        smooth = (
            0.50
            + 0.24 * math.sin(math.tau * frequency * t + phase)
            + 0.11 * math.sin(math.tau * (frequency + 1.0) * t - phase / 2)
        )
        values.append(min(1.0, max(0.0, smooth + rng.uniform(-0.018, 0.018))))
    return tuple(values)


def _edge_key(column: int, row: int, side: str) -> str:
    if side == "left" and column > 0:
        return f"vertical:{column - 1}:{row}"
    if side == "right" and column < GRID_WIDTH - 1:
        return f"vertical:{column}:{row}"
    if side == "top" and row > 0:
        return f"horizontal:{column}:{row - 1}"
    if side == "bottom" and row < GRID_HEIGHT - 1:
        return f"horizontal:{column}:{row}"
    return f"outer:{column}:{row}:{side}"


def _labels_for(key: str) -> tuple[str, ...]:
    if key == "vertical:0:0":
        return ("River Alba", "survey-1847")
    if key == "vertical:1:0":
        return ("Old Mill Road", "survey-1847")
    if key == "vertical:0:1":
        return ("Canal District", "survey-1852")
    if key == "vertical:1:1":
        return ("East Ridge", "survey-1852")
    if key.startswith("horizontal:"):
        column = key.split(":")[1]
        return (f"North-South route {column}", "contour-120m")
    return (key,)


def make_demo_fragments() -> tuple[list[MapFragment], dict[str, tuple[float, float]]]:
    """Create six shuffled fragments and their known placement.

    Boundary IDs are local to each fragment on purpose. Consumers must use the
    compound identity ``(fragment_id, edge_id)``.
    """

    fragments: list[MapFragment] = []
    truth: dict[str, tuple[float, float]] = {}
    for row in range(GRID_HEIGHT):
        for column in range(GRID_WIDTH):
            fragment_id = f"fragment-{chr(65 + row * GRID_WIDTH + column)}"
            boundaries = []
            for side in ("top", "right", "bottom", "left"):
                key = _edge_key(column, row, side)
                boundaries.append(
                    BoundarySignature(
                        fragment_id=fragment_id,
                        edge_id=f"edge-{side}",
                        side=side,
                        profile=_profile(key),
                        labels=_labels_for(key),
                        confidence=0.98 if not key.startswith("outer:") else 0.90,
                    )
                )
            fragments.append(
                MapFragment(
                    id=fragment_id,
                    crs=DEMO_CRS,
                    width=TILE_WIDTH,
                    height=TILE_HEIGHT,
                    source_uri=f"asset://demo/{fragment_id}.png",
                    provenance={
                        "dataset": "geoweave-synthetic-grid-v1",
                        "kind": "synthetic",
                        "license": "generated-demo",
                        "ground_truth_cell": [column, row],
                    },
                    boundaries=tuple(boundaries),
                )
            )
            truth[fragment_id] = (column * TILE_WIDTH, row * TILE_HEIGHT)

    # Fixed shuffle demonstrates that assembly does not depend on input order.
    order = (4, 1, 5, 0, 3, 2)
    return [fragments[index] for index in order], truth


def demo_manifest() -> dict[str, Any]:
    fragments, truth = make_demo_fragments()
    return {
        "dataset": "geoweave-synthetic-grid-v1",
        "crs": DEMO_CRS,
        "fragment_count": len(fragments),
        "ground_truth": {
            fragment_id: {"x": point[0], "y": point[1]}
            for fragment_id, point in sorted(truth.items())
        },
    }

