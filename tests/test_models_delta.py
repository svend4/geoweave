from __future__ import annotations

from datetime import datetime, timezone
import unittest

from geoweave.delta import (
    HashConflictError,
    RevisionConflictError,
    apply_delta,
    scene_hash,
    transform_geometry,
    verify_delta,
)
from geoweave.models import (
    BoundarySignature,
    DeltaOperation,
    Feature,
    MapDelta,
    MapFragment,
    MapSceneSpec,
    MatchHypothesis,
    ModelValidationError,
    Transform,
    canonical_hash,
    canonical_json,
)
from geoweave.store import (
    RevisionNotFoundError,
    SceneConflictError,
    SceneStore,
)


CREATED_AT = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


def make_scene() -> MapSceneSpec:
    feature = Feature(
        id="landmark-1",
        geometry={"type": "Point", "coordinates": [1.0, 2.0]},
        properties={"name": "Tower"},
        style={"color": "red", "stroke": {"width": 1, "opacity": 0.8}},
    )
    return MapSceneSpec(
        scene_id="city",
        crs="EPSG:4326",
        revision=0,
        features={feature.id: feature},
        assets={"tiles": {"uri": "asset://tiles"}},
    )


class ModelTests(unittest.TestCase):
    def test_boundary_keys_include_fragment_id(self) -> None:
        left = BoundarySignature(
            fragment_id="fragment-a",
            edge_id="north",
            side="north",
            profile=(0, 0.5, 1),
            labels=("road",),
            confidence=0.9,
        )
        right = BoundarySignature(
            fragment_id="fragment-b",
            edge_id="north",
            side="north",
            profile=(0, 0.5, 1),
            labels=("road",),
            confidence=0.8,
        )
        self.assertEqual(left.key, ("fragment-a", "north"))
        self.assertEqual(right.key, ("fragment-b", "north"))
        self.assertNotEqual(left.key, right.key)

    def test_fragment_requires_boundary_ownership_and_unique_edge_key(self) -> None:
        boundary = BoundarySignature(
            "fragment-a", "edge-1", "left", (1.0,), (), 1.0
        )
        fragment = MapFragment(
            id="fragment-a",
            crs="EPSG:3857",
            width=256,
            height=256,
            source_uri="file:///fragment-a.png",
            provenance={"scanner": "unit-test"},
            boundaries=(boundary,),
        )
        self.assertEqual(fragment.boundaries[0].key, ("fragment-a", "edge-1"))
        with self.assertRaises(ModelValidationError):
            MapFragment(
                id="fragment-b",
                crs="EPSG:3857",
                width=256,
                height=256,
                source_uri="file:///fragment-b.png",
                provenance={},
                boundaries=(boundary,),
            )
        with self.assertRaises(ModelValidationError):
            MapFragment(
                id="fragment-a",
                crs="EPSG:3857",
                width=256,
                height=256,
                source_uri="file:///fragment-a.png",
                provenance={},
                boundaries=(boundary, boundary),
            )

    def test_match_uses_qualified_source_and_target_edge_keys(self) -> None:
        hypothesis = MatchHypothesis(
            id="match-1",
            source_fragment_id="a",
            source_edge_id="edge",
            target_fragment_id="b",
            target_edge_id="edge",
            transform=Transform(2, 3),
            component_scores={"profile": 0.7},
            evidence={"algorithm": "test"},
            confidence=0.75,
            accepted=True,
        )
        self.assertEqual(hypothesis.source_edge_key, ("a", "edge"))
        self.assertEqual(hypothesis.target_edge_key, ("b", "edge"))

    def test_ids_confidence_and_scale_are_validated(self) -> None:
        with self.assertRaises(ModelValidationError):
            Feature("", {"type": "Point", "coordinates": [0, 0]})
        with self.assertRaises(ModelValidationError):
            Transform(0, 0, scale=0)
        with self.assertRaises(ModelValidationError):
            BoundarySignature("f", "e", "left", (), (), 1.01)

    def test_scene_feature_key_must_equal_feature_id(self) -> None:
        feature = Feature("a", {"type": "Point", "coordinates": [0, 0]})
        with self.assertRaises(ModelValidationError):
            MapSceneSpec("scene", "EPSG:4326", 0, {"b": feature})

    def test_json_inputs_are_defensively_copied(self) -> None:
        geometry = {"type": "Point", "coordinates": [1, 2]}
        properties = {"nested": {"value": 1}}
        feature = Feature("feature", geometry, properties)
        geometry["coordinates"][0] = 99
        properties["nested"]["value"] = 99
        self.assertEqual(feature.geometry["coordinates"], [1, 2])
        self.assertEqual(feature.properties["nested"]["value"], 1)

    def test_canonical_serialisation_is_order_independent(self) -> None:
        left = {"b": 2, "a": {"y": 2, "x": 1}}
        right = {"a": {"x": 1, "y": 2}, "b": 2}
        self.assertEqual(canonical_json(left), canonical_json(right))
        self.assertEqual(canonical_hash(left), canonical_hash(right))


class DeltaTests(unittest.TestCase):
    def test_apply_delta_is_atomic_and_preserves_input(self) -> None:
        scene = make_scene()
        delta = MapDelta(
            delta_id="delta-1",
            base_revision=0,
            new_revision=1,
            author="tester",
            operations=(
                DeltaOperation(
                    "move",
                    "landmark-1",
                    Transform(dx=10, dy=-1, scale=2),
                ),
                DeltaOperation(
                    "style",
                    "landmark-1",
                    {"color": "blue", "stroke": {"opacity": None, "width": 2}},
                ),
                DeltaOperation(
                    "upsert",
                    "road-1",
                    {
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[0, 0], [1, 1]],
                        },
                        "properties": {"class": "road"},
                        "style": {},
                    },
                ),
            ),
            created_at=CREATED_AT,
        )

        result = apply_delta(scene, delta)

        self.assertEqual(scene.revision, 0)
        self.assertEqual(
            scene.features["landmark-1"].geometry["coordinates"], [1.0, 2.0]
        )
        self.assertEqual(result.revision, 1)
        self.assertEqual(
            result.features["landmark-1"].geometry["coordinates"], [12.0, 3.0]
        )
        self.assertEqual(result.features["landmark-1"].style["color"], "blue")
        self.assertEqual(
            result.features["landmark-1"].style["stroke"], {"width": 2}
        )
        self.assertIn("road-1", result.features)

    def test_transform_geometry_rotates_and_preserves_z(self) -> None:
        transformed = transform_geometry(
            {"type": "Point", "coordinates": [1, 0, 8]},
            Transform(dx=2, dy=3, rotation_deg=90),
        )
        x, y, z = transformed["coordinates"]
        self.assertAlmostEqual(x, 2.0)
        self.assertAlmostEqual(y, 4.0)
        self.assertEqual(z, 8)

    def test_revision_and_hash_preconditions(self) -> None:
        scene = make_scene()
        operation = DeltaOperation(
            "style", "landmark-1", {"color": "green"}
        )
        stale = MapDelta(
            "stale",
            9,
            10,
            "tester",
            (operation,),
            CREATED_AT,
        )
        with self.assertRaises(RevisionConflictError):
            apply_delta(scene, stale)

        wrong_hash = "0" * 64
        delta = MapDelta(
            "wrong-hash",
            0,
            1,
            "tester",
            (operation,),
            CREATED_AT,
            base_hash=wrong_hash,
        )
        with self.assertRaises(HashConflictError):
            apply_delta(scene, delta)

    def test_new_hash_is_verified(self) -> None:
        scene = make_scene()
        operation = DeltaOperation(
            "style", "landmark-1", {"color": "green"}
        )
        draft = MapDelta(
            "checked",
            0,
            1,
            "tester",
            (operation,),
            CREATED_AT,
        )
        expected = apply_delta(scene, draft)
        checked = MapDelta(
            "checked",
            0,
            1,
            "tester",
            (operation,),
            CREATED_AT,
            base_hash=scene_hash(scene),
            new_hash=scene_hash(expected),
        )
        self.assertEqual(scene_hash(apply_delta(scene, checked)), scene_hash(expected))

    def test_verify_delta_reports_failure_without_raising(self) -> None:
        scene = make_scene()
        stale = MapDelta(
            "stale",
            2,
            3,
            "tester",
            (DeltaOperation("delete", "landmark-1"),),
            CREATED_AT,
        )
        report = verify_delta(scene, stale)
        self.assertFalse(report.valid)
        self.assertTrue(report.errors)


class SceneStoreTests(unittest.TestCase):
    def test_store_is_idempotent_and_replays_history(self) -> None:
        scene = make_scene()
        store = SceneStore([scene])
        first = MapDelta(
            "delta-1",
            0,
            1,
            "tester",
            (
                DeltaOperation(
                    "style", "landmark-1", {"color": "green"}
                ),
            ),
            CREATED_AT,
            base_hash=scene_hash(scene),
        )
        at_one = store.apply_delta("city", first)
        retried = store.apply_delta("city", first)
        self.assertEqual(scene_hash(at_one), scene_hash(retried))
        self.assertEqual(len(store.history("city")), 1)
        self.assertEqual(
            scene_hash(store.replay("city")), scene_hash(store.get("city"))
        )
        self.assertTrue(store.verify_history("city").valid)

    def test_delta_id_cannot_be_reused_with_different_content(self) -> None:
        store = SceneStore([make_scene()])
        original = MapDelta(
            "same-id",
            0,
            1,
            "tester",
            (DeltaOperation("style", "landmark-1", {"color": "green"}),),
            CREATED_AT,
        )
        store.apply("city", original)
        conflicting = MapDelta(
            "same-id",
            1,
            2,
            "tester",
            (DeltaOperation("style", "landmark-1", {"color": "blue"}),),
            CREATED_AT,
        )
        with self.assertRaises(SceneConflictError):
            store.apply("city", conflicting)

    def test_replay_rejects_unknown_revision(self) -> None:
        store = SceneStore([make_scene()])
        with self.assertRaises(RevisionNotFoundError):
            store.replay("city", through_revision=1)


if __name__ == "__main__":
    unittest.main()
