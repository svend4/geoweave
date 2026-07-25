from __future__ import annotations

import unittest

from geoweave.delta import apply_delta
from geoweave.demo_data import DEMO_CRS, make_demo_fragments
from geoweave.models import MatchHypothesis, Placement, Transform
from geoweave.project import scene_delta
from geoweave.scene import build_scene, fragment_polygon, scene_bounds


class SceneCompilationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fragments, self.truth = make_demo_fragments()
        self.index = {fragment.id: fragment for fragment in self.fragments}

    def test_fragment_polygon_applies_translation(self) -> None:
        fragment = self.index["fragment-A"]
        placement = Placement("fragment-A", Transform(240, 180), 0.9)
        polygon = fragment_polygon(fragment, placement)
        self.assertEqual(polygon[0], [240.0, 180.0])
        self.assertEqual(polygon[2], [480.0, 360.0])
        self.assertEqual(polygon[0], polygon[-1])

    def test_scene_preserves_seam_evidence_and_replays_delta(self) -> None:
        source = self.index["fragment-A"]
        target = self.index["fragment-B"]
        placements = {
            "fragment-A": Placement("fragment-A", Transform(0, 0), 1.0),
            "fragment-B": Placement("fragment-B", Transform(240, 0), 0.95),
        }
        hypothesis = MatchHypothesis(
            id="match-a-b",
            source_fragment_id="fragment-A",
            source_edge_id="edge-right",
            target_fragment_id="fragment-B",
            target_edge_id="edge-left",
            transform=Transform(240, 0),
            component_scores={"profile": 0.99, "labels": 1.0},
            evidence={"method": "synthetic-test"},
            confidence=0.98,
            accepted=True,
        )
        base = build_scene(
            scene_id="test-scene",
            crs=DEMO_CRS,
            fragments=(source, target),
            placements={},
            hypotheses=(),
            revision=0,
        )
        self.assertEqual(set(base.assets), {"fragment-A", "fragment-B"})
        target_scene = build_scene(
            scene_id="test-scene",
            crs=DEMO_CRS,
            fragments=(source, target),
            placements=placements,
            hypotheses=(hypothesis,),
            revision=1,
        )
        delta = scene_delta(
            base, target_scene, delta_id="test-build-1", author="tests"
        )
        replayed = apply_delta(base, delta)

        self.assertEqual(replayed, target_scene)
        self.assertIn("seam:match-a-b", replayed.features)
        seam = replayed.features["seam:match-a-b"]
        self.assertEqual(seam.properties["source"]["fragment_id"], "fragment-A")
        self.assertAlmostEqual(seam.properties["confidence"], 0.98)
        self.assertEqual(
            scene_bounds(replayed),
            {"min_x": 0.0, "min_y": 0.0, "max_x": 480.0, "max_y": 180.0},
        )


if __name__ == "__main__":
    unittest.main()

