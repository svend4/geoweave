from __future__ import annotations

import unittest

from geoweave.assembly import assemble_fragments
from geoweave.demo_data import (
    TILE_HEIGHT,
    TILE_WIDTH,
    make_demo_fragments,
)
from geoweave.geometry import (
    composite_edge_key,
    correlation_similarity,
    label_jaccard,
    normalized_rmse,
    profile_correlation,
    relative_transform,
    resample_profile,
    sides_are_compatible,
)
from geoweave.matching import MatchingConfig, generate_hypotheses
from geoweave.models import BoundarySignature, MapFragment


class GeometryTests(unittest.TestCase):
    def test_resample_preserves_endpoints_and_interpolates(self) -> None:
        self.assertEqual(resample_profile((0.0, 1.0), 5), (0.0, 0.25, 0.5, 0.75, 1.0))
        self.assertEqual(resample_profile((0.5,), 3), (0.5, 0.5, 0.5))
        with self.assertRaises(ValueError):
            resample_profile((), 4)
        with self.assertRaises(ValueError):
            resample_profile((1.0,), 0)

    def test_profile_metrics_have_clear_ranges(self) -> None:
        profile = (0.0, 0.2, 0.8, 1.0)
        self.assertAlmostEqual(normalized_rmse(profile, profile), 0.0)
        self.assertAlmostEqual(profile_correlation(profile, profile), 1.0)
        self.assertAlmostEqual(correlation_similarity(profile, profile), 1.0)
        self.assertAlmostEqual(
            profile_correlation(profile, tuple(reversed(profile))), -1.0
        )
        self.assertGreater(normalized_rmse(profile, tuple(reversed(profile))), 0.5)

    def test_labels_sides_and_composite_keys(self) -> None:
        self.assertAlmostEqual(
            label_jaccard(("River Alba", "Survey"), ("river alba", "Road")),
            1.0 / 3.0,
        )
        self.assertEqual(label_jaccard((), ()), 0.0)
        self.assertTrue(sides_are_compatible("right", "west"))
        self.assertTrue(sides_are_compatible("north", "bottom"))
        self.assertFalse(sides_are_compatible("left", "top"))
        self.assertNotEqual(
            composite_edge_key("fragment-A", "edge-left"),
            composite_edge_key("fragment-B", "edge-left"),
        )

    def test_relative_transform_covers_all_cardinal_directions(self) -> None:
        fragments, _ = make_demo_fragments()
        by_id = {fragment.id: fragment for fragment in fragments}
        left = by_id["fragment-A"]
        right = by_id["fragment-B"]
        edge = {boundary.side: boundary for boundary in left.boundaries}
        right_edge = {boundary.side: boundary for boundary in right.boundaries}
        transform = relative_transform(
            left, edge["right"], right, right_edge["left"]
        )
        self.assertEqual((transform.dx, transform.dy), (TILE_WIDTH, 0.0))
        inverse_direction = relative_transform(
            right, right_edge["left"], left, edge["right"]
        )
        self.assertEqual(
            (inverse_direction.dx, inverse_direction.dy), (-TILE_WIDTH, 0.0)
        )


class MatchingAndAssemblyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fragments, self.truth = make_demo_fragments()
        self.config = MatchingConfig(
            top_k_per_edge=2,
            min_confidence=0.25,
        )

    def test_hypotheses_are_deterministic_explainable_and_pruned(self) -> None:
        hypotheses = generate_hypotheses(self.fragments, self.config)
        shuffled_again = list(reversed(self.fragments))
        self.assertEqual(
            [hypothesis.id for hypothesis in hypotheses],
            [
                hypothesis.id
                for hypothesis in generate_hypotheses(
                    shuffled_again, self.config
                )
            ],
        )
        self.assertTrue(hypotheses)
        edge_use: dict[tuple[str, str], int] = {}
        for hypothesis in hypotheses:
            self.assertNotEqual(
                hypothesis.source_fragment_id,
                hypothesis.target_fragment_id,
            )
            self.assertIn("profile_rmse", hypothesis.component_scores)
            self.assertIn("profile_correlation", hypothesis.component_scores)
            self.assertIn("labels", hypothesis.component_scores)
            self.assertIn("boundary_confidence", hypothesis.component_scores)
            self.assertIn("target_profile_reversed", hypothesis.evidence)
            for key in (
                hypothesis.source_edge_key,
                hypothesis.target_edge_key,
            ):
                edge_use[key] = edge_use.get(key, 0) + 1
        self.assertLessEqual(max(edge_use.values()), self.config.top_k_per_edge)

    def test_demo_assembly_recovers_known_grid(self) -> None:
        hypotheses = generate_hypotheses(self.fragments, self.config)
        result = assemble_fragments(
            self.fragments,
            hypotheses,
            anchor_id="fragment-A",
            min_confidence=0.70,
        )
        self.assertEqual(set(result.placements), set(self.truth))
        for fragment_id, expected in self.truth.items():
            transform = result.placements[fragment_id].transform
            self.assertAlmostEqual(transform.dx, expected[0])
            self.assertAlmostEqual(transform.dy, expected[1])
            self.assertAlmostEqual(transform.rotation_deg, 0.0)
            self.assertAlmostEqual(transform.scale, 1.0)

        self.assertEqual(
            len(result.accepted_hypotheses), len(self.fragments) - 1
        )
        self.assertTrue(
            all(item.accepted for item in result.accepted_hypotheses)
        )
        self.assertTrue(
            all(not item.accepted for item in result.alternatives)
        )
        self.assertTrue(result.verification["valid"])
        self.assertEqual(result.verification["unplaced"], [])
        self.assertEqual(result.verification["overlaps"], [])
        self.assertAlmostEqual(
            result.verification["gaps"]["axis_aligned_area"], 0.0
        )
        self.assertGreater(result.verification["mean_confidence"], 0.9)

    def test_disconnected_fragment_is_reported_as_unplaced(self) -> None:
        fragments = self.fragments[:2]
        isolated = MapFragment(
            id="fragment-isolated",
            crs=fragments[0].crs,
            width=100.0,
            height=100.0,
            source_uri="asset://isolated.png",
            provenance={"kind": "test"},
            boundaries=(
                BoundarySignature(
                    fragment_id="fragment-isolated",
                    edge_id="edge-top",
                    side="top",
                    profile=(0.0, 1.0, 0.0),
                    labels=("isolated",),
                    confidence=0.9,
                ),
            ),
        )
        all_fragments = [*fragments, isolated]
        hypotheses = generate_hypotheses(all_fragments, self.config)
        result = assemble_fragments(
            all_fragments,
            hypotheses,
            anchor_id=fragments[0].id,
            min_confidence=0.99,
        )
        self.assertIn("fragment-isolated", result.verification["unplaced"])
        self.assertFalse(result.verification["valid"])

    def test_invalid_matching_configuration_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            MatchingConfig(top_k_per_edge=0)
        with self.assertRaises(ValueError):
            MatchingConfig(
                rmse_weight=0,
                correlation_weight=0,
                label_weight=0,
                boundary_confidence_weight=0,
            )


if __name__ == "__main__":
    unittest.main()
