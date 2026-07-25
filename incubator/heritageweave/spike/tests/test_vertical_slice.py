"""End-to-end checks for the bounded HeritageWeave vertical slice."""

from __future__ import annotations

import ast
from copy import deepcopy
import json
from pathlib import Path
import unittest

from evidence_kernel_ref import CanonicalCodec
from heritageweave import (
    Correspondence,
    Point2D,
    ReconstructionResult,
    estimate_homography_ransac,
    make_synthetic_dataset,
    reconstruct,
)
from heritageweave.evidence_adapter import adapt_reconstruction


SPIKE_ROOT = Path(__file__).resolve().parents[1]
HERITAGE_ROOT = SPIKE_ROOT.parent
FIXTURE_ROOT = HERITAGE_ROOT / "fixtures" / "synthetic"


class HeritageVerticalSliceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dataset = make_synthetic_dataset()
        cls.result = reconstruct(cls.dataset)

    def test_runtime_matches_the_versioned_fixture_blueprint(self) -> None:
        manifest = json.loads(
            (FIXTURE_ROOT / "manifest.json").read_text(encoding="utf-8")
        )
        truth = json.loads(
            (FIXTURE_ROOT / "ground-truth.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["dataset_id"], self.dataset.id)
        self.assertEqual(12, len(self.dataset.fragments))
        self.assertEqual(17, len(self.dataset.ground_truth.adjacencies))
        self.assertEqual(12, truth["expected_counts"]["placements"])
        self.assertEqual(17, truth["expected_counts"]["seams"])

        expected_fragment_ids = {
            item["fragment_id"] for item in manifest["fragments"]
        }
        self.assertEqual(
            expected_fragment_ids,
            {fragment.id for fragment in self.dataset.fragments},
        )
        for fragment in self.dataset.fragments:
            self.assertEqual(4, len(fragment.interfaces))
            self.assertEqual(
                {"material", "ink", "text"},
                {
                    name
                    for name, channel in fragment.channels.items()
                    if channel.status == "unavailable"
                },
            )

    def test_matching_beam_and_metrics_are_deterministic(self) -> None:
        self.assertEqual(17, len(self.result.hypotheses))
        self.assertEqual(3, len(self.result.branches))
        self.assertTrue(self.result.ground_truth_in_top3)
        join_sets = {frozenset(branch.join_ids) for branch in self.result.branches}
        self.assertEqual(3, len(join_sets))
        self.assertEqual([17, 16, 16], [len(branch.join_ids) for branch in self.result.branches])
        self.assertEqual(
            17,
            len(set().union(*(set(branch.join_ids) for branch in self.result.branches))),
        )
        self.assertEqual(
            [1.0, 1.0, 1.0],
            [metric.adjacency_precision for metric in self.result.metrics],
        )
        for actual, expected in zip(
            [metric.adjacency_recall for metric in self.result.metrics],
            [1.0, 16 / 17, 16 / 17],
            strict=True,
        ):
            self.assertAlmostEqual(expected, actual)
        self.assertEqual(
            [True, False, False],
            [metric.exact_adjacency_match for metric in self.result.metrics],
        )
        for metric in self.result.metrics:
            self.assertLessEqual(metric.placement_rmse_px, 0.5)
            self.assertLessEqual(metric.p95_reprojection_error_px, 1.5)

        reversed_result = reconstruct(tuple(reversed(self.dataset.fragments)))
        self.assertEqual(
            [item.id for item in self.result.hypotheses],
            [item.id for item in reversed_result.hypotheses],
        )
        self.assertEqual(
            [item.id for item in self.result.branches],
            [item.id for item in reversed_result.branches],
        )

    def test_scores_keep_unavailable_channels_explicit(self) -> None:
        for hypothesis in self.result.hypotheses:
            self.assertEqual("available", hypothesis.channels["geometry"].status)
            self.assertEqual("available", hypothesis.channels["keypoints"].status)
            for name in ("material", "ink", "text"):
                channel = hypothesis.channels[name]
                self.assertEqual("unavailable", channel.status)
                self.assertIsNone(channel.rank_score)
                self.assertTrue(channel.reason)
            self.assertEqual(
                "rank_score_not_probability",
                hypothesis.evidence["score_semantics"],
            )
            self.assertEqual(6, len(hypothesis.homography.inlier_ids))
            self.assertEqual(2, len(hypothesis.homography.evaluation_ids))
            fit_ids = set(hypothesis.evidence["fit_correspondence_ids"])
            held_out_ids = set(hypothesis.evidence["held_out_evaluation_ids"])
            self.assertEqual(set(hypothesis.homography.inlier_ids), fit_ids)
            self.assertEqual(set(hypothesis.homography.evaluation_ids), held_out_ids)
            self.assertTrue(fit_ids.isdisjoint(held_out_ids))
            geometry_details = hypothesis.channels["geometry"].details
            self.assertFalse(geometry_details["independent_channel"])
            self.assertEqual(
                "evaluated-after-keypoint-derived-homography",
                geometry_details["conditioning"],
            )

    def test_evidence_projection_preserves_alternatives_and_replays(self) -> None:
        original = deepcopy(self.dataset)
        run = adapt_reconstruction(self.dataset, self.result)
        summary = run["run_summary"]

        self.assertEqual(self.dataset, original)
        self.assertTrue(summary["replay_verified"])
        self.assertEqual("in-memory-replay-only", summary["materialization_status"])
        self.assertEqual(
            run["committed_snapshot_hash"],
            summary["result_snapshot_hash"],
        )
        self.assertEqual(
            run["committed_snapshot_hash"],
            CanonicalCodec().document_hash(run["replayed_snapshot"]),
        )
        self.assertEqual(12, summary["counts"]["source_artifacts"])
        self.assertEqual(12, summary["counts"]["fragment_observations"])
        self.assertEqual(48, summary["counts"]["interface_observations"])
        self.assertEqual(17, summary["counts"]["claims"])
        self.assertEqual(34, summary["counts"]["evidence_links"])
        self.assertEqual(34, summary["counts"]["confidence_statements"])
        self.assertEqual(3, summary["counts"]["hypotheses"])
        self.assertEqual(2, len(summary["retained_alternative_ids"]))
        self.assertNotIn(
            summary["selected_hypothesis_id"],
            summary["retained_alternative_ids"],
        )

        confidence_values = [
            operation["value"]
            for operation in run["delta"]["operations"]
            if operation.get("object_type") == "confidence-statement"
        ]
        self.assertEqual(34, len(confidence_values))
        self.assertTrue(
            all(item["kind"] == "raw-score" for item in confidence_values)
        )

    def test_evidence_projection_excludes_ground_truth_evaluation(self) -> None:
        evaluated = adapt_reconstruction(self.dataset, self.result)
        reconstruction_only = ReconstructionResult(
            hypotheses=self.result.hypotheses,
            branches=self.result.branches,
            metrics=(),
            ground_truth_in_top3=None,
        )
        without_evaluation = adapt_reconstruction(
            self.dataset,
            reconstruction_only,
        )

        self.assertEqual(evaluated["delta"], without_evaluation["delta"])
        self.assertEqual(
            evaluated["committed_snapshot_hash"],
            without_evaluation["committed_snapshot_hash"],
        )
        serialized_delta = json.dumps(evaluated["delta"], sort_keys=True)
        self.assertNotIn("ground-truth", serialized_delta)
        self.assertNotIn("adjacency-precision", serialized_delta)
        self.assertEqual(
            "heritageweave.synthetic-evidence-projection",
            evaluated["delta"]["producer"]["algorithm_id"],
        )

    def test_domain_models_are_deeply_immutable(self) -> None:
        fragment = self.dataset.fragments[0]
        hypothesis = self.result.hypotheses[0]
        branch = self.result.branches[0]
        seam_id = next(iter(self.dataset.ground_truth.seams))
        with self.assertRaises(TypeError):
            fragment.channels["geometry"] = fragment.channels["geometry"]
        with self.assertRaises(TypeError):
            hypothesis.homography.residuals["new"] = 0.0
        with self.assertRaises(TypeError):
            branch.placements[fragment.id] = branch.placements[fragment.id]
        with self.assertRaises(TypeError):
            branch.diagnostics["new"] = True
        with self.assertRaises(TypeError):
            self.dataset.ground_truth.seams[seam_id] = (
                "interface:invalid:a",
                "interface:invalid:b",
            )
        self.assertEqual(self.dataset, deepcopy(self.dataset))

    def test_ransac_does_not_let_a_lexicographic_outlier_own_the_fit(self) -> None:
        coordinates = (
            (0.0, 0.0),
            (1.0, 0.0),
            (0.0, 1.0),
            (1.0, 1.0),
            (2.0, 0.0),
            (0.0, 2.0),
            (2.0, 2.0),
            (3.0, 1.0),
            (1.0, 3.0),
            (3.0, 3.0),
            (2.0, 1.0),
        )
        exact = tuple(
            Correspondence(
                id=f"b{index:02d}",
                source_keypoint_id=f"source:b{index:02d}",
                target_keypoint_id=f"target:b{index:02d}",
                source_point=Point2D(x, y),
                target_point=Point2D(x + 10.0, y - 4.0),
                descriptor_distance=0.0,
            )
            for index, (x, y) in enumerate(coordinates)
        )
        outlier = Correspondence(
            id="a-outlier",
            source_keypoint_id="source:a-outlier",
            target_keypoint_id="target:a-outlier",
            source_point=Point2D(4.0, 4.0),
            target_point=Point2D(-100.0, 100.0),
            descriptor_distance=1.0,
        )
        fitted = estimate_homography_ransac(
            (outlier, *exact),
            threshold_px=0.01,
            max_trials=96,
        )
        self.assertIsNotNone(fitted)
        assert fitted is not None
        self.assertEqual(
            {item.id for item in exact},
            set(fitted.inlier_ids),
        )
    def test_domain_runtime_does_not_import_geoweave(self) -> None:
        package = SPIKE_ROOT / "src" / "heritageweave"
        kernel_importers = set()
        for path in package.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            imports = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.extend(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.append(node.module)
            self.assertFalse(
                any(name == "geoweave" or name.startswith("geoweave.") for name in imports),
                path,
            )
            if any(
                name == "evidence_kernel_ref"
                or name.startswith("evidence_kernel_ref.")
                for name in imports
            ):
                kernel_importers.add(path.name)
        self.assertEqual({"evidence_adapter.py"}, kernel_importers)


if __name__ == "__main__":
    unittest.main()
