"""Compile an assembly into a semantic, GeoJSON-compatible map scene."""

from __future__ import annotations

import math
from typing import Iterable, Mapping

from .models import (
    Feature,
    MapFragment,
    MapSceneSpec,
    MatchHypothesis,
    Placement,
    Transform,
)


def transform_point(x: float, y: float, transform: Transform) -> list[float]:
    """Apply scale, rotation, and translation to one local point."""

    radians = math.radians(transform.rotation_deg)
    scaled_x = x * transform.scale
    scaled_y = y * transform.scale
    return [
        transform.dx + scaled_x * math.cos(radians) - scaled_y * math.sin(radians),
        transform.dy + scaled_x * math.sin(radians) + scaled_y * math.cos(radians),
    ]


def fragment_polygon(fragment: MapFragment, placement: Placement) -> list[list[float]]:
    points = [
        transform_point(0.0, 0.0, placement.transform),
        transform_point(fragment.width, 0.0, placement.transform),
        transform_point(fragment.width, fragment.height, placement.transform),
        transform_point(0.0, fragment.height, placement.transform),
    ]
    return [*points, points[0]]


def boundary_line(
    fragment: MapFragment, placement: Placement, side: str
) -> list[list[float]]:
    endpoints = {
        "top": ((0.0, 0.0), (fragment.width, 0.0)),
        "right": ((fragment.width, 0.0), (fragment.width, fragment.height)),
        "bottom": ((0.0, fragment.height), (fragment.width, fragment.height)),
        "left": ((0.0, 0.0), (0.0, fragment.height)),
    }
    try:
        start, end = endpoints[side.lower()]
    except KeyError as exc:
        raise ValueError(f"unsupported boundary side: {side!r}") from exc
    return [
        transform_point(*start, placement.transform),
        transform_point(*end, placement.transform),
    ]


def build_scene(
    *,
    scene_id: str,
    crs: str,
    fragments: Iterable[MapFragment],
    placements: Mapping[str, Placement],
    hypotheses: Iterable[MatchHypothesis],
    revision: int,
) -> MapSceneSpec:
    """Create fragment footprints and evidence-bearing seam features."""

    fragment_index = {fragment.id: fragment for fragment in fragments}
    features: dict[str, Feature] = {}
    assets: dict[str, dict[str, object]] = {
        fragment.id: {
            "uri": fragment.source_uri,
            "provenance": fragment.provenance,
        }
        for fragment in sorted(fragment_index.values(), key=lambda item: item.id)
    }

    for fragment_id in sorted(placements):
        fragment = fragment_index[fragment_id]
        placement = placements[fragment_id]
        feature_id = f"fragment:{fragment_id}"
        features[feature_id] = Feature(
            id=feature_id,
            geometry={
                "type": "Polygon",
                "coordinates": [fragment_polygon(fragment, placement)],
            },
            properties={
                "type": "fragment",
                "fragment_id": fragment.id,
                "source_uri": fragment.source_uri,
                "confidence": placement.confidence,
                "provenance": fragment.provenance,
                "transform": {
                    "dx": placement.transform.dx,
                    "dy": placement.transform.dy,
                    "rotation_deg": placement.transform.rotation_deg,
                    "scale": placement.transform.scale,
                },
            },
            style={
                "fill": "#dbe9dc",
                "stroke": "#456b5b",
                "opacity": 0.50 + placement.confidence * 0.42,
            },
        )

    for hypothesis in sorted(hypotheses, key=lambda item: item.id):
        if not hypothesis.accepted:
            continue
        source_fragment = fragment_index[hypothesis.source_fragment_id]
        source_placement = placements[hypothesis.source_fragment_id]
        source_boundary = next(
            boundary
            for boundary in source_fragment.boundaries
            if boundary.edge_id == hypothesis.source_edge_id
        )
        feature_id = f"seam:{hypothesis.id}"
        features[feature_id] = Feature(
            id=feature_id,
            geometry={
                "type": "LineString",
                "coordinates": boundary_line(
                    source_fragment, source_placement, source_boundary.side
                ),
            },
            properties={
                "type": "seam",
                "hypothesis_id": hypothesis.id,
                "source": {
                    "fragment_id": hypothesis.source_fragment_id,
                    "edge_id": hypothesis.source_edge_id,
                },
                "target": {
                    "fragment_id": hypothesis.target_fragment_id,
                    "edge_id": hypothesis.target_edge_id,
                },
                "confidence": hypothesis.confidence,
                "component_scores": hypothesis.component_scores,
                "evidence": hypothesis.evidence,
                "accepted": True,
            },
            style={
                "stroke": "#d56b32"
                if hypothesis.confidence < 0.80
                else "#16695f",
                "stroke_width": 2.0 + hypothesis.confidence * 2.0,
                "opacity": 0.55 + hypothesis.confidence * 0.45,
            },
        )

    return MapSceneSpec(
        scene_id=scene_id,
        crs=crs,
        revision=revision,
        features=features,
        assets=assets,
    )


def scene_bounds(scene: MapSceneSpec) -> dict[str, float]:
    """Return a simple extent for all coordinates in a scene."""

    coordinates: list[list[float]] = []
    for feature in scene.features.values():
        geometry = feature.geometry
        if geometry.get("type") == "Polygon":
            coordinates.extend(geometry.get("coordinates", [[]])[0])
        elif geometry.get("type") == "LineString":
            coordinates.extend(geometry.get("coordinates", []))
    if not coordinates:
        return {"min_x": 0.0, "min_y": 0.0, "max_x": 0.0, "max_y": 0.0}
    xs = [float(point[0]) for point in coordinates]
    ys = [float(point[1]) for point in coordinates]
    return {
        "min_x": min(xs),
        "min_y": min(ys),
        "max_x": max(xs),
        "max_y": max(ys),
    }

