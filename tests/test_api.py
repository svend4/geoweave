from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from geoweave.api import create_app
from geoweave.project import EvidenceAtlas


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(create_app(EvidenceAtlas.demo()))

    def test_read_endpoints_expose_scene_evidence_and_history(self) -> None:
        health = self.client.get("/api/health")
        scene = self.client.get("/api/scene")
        assembly = self.client.get("/api/assembly")
        history = self.client.get("/api/history")

        self.assertEqual(health.status_code, 200)
        self.assertTrue(health.json()["replay_verified"])
        self.assertEqual(scene.status_code, 200)
        self.assertEqual(scene.json()["revision"], 1)
        self.assertEqual(len(scene.json()["features"]), 11)
        self.assertEqual(assembly.status_code, 200)
        self.assertEqual(
            sum(item["accepted"] for item in assembly.json()["hypotheses"]), 5
        )
        self.assertEqual(history.status_code, 200)
        self.assertTrue(history.json()["replay_verified"])

    def test_rebuild_appends_a_verified_revision(self) -> None:
        result = self.client.post(
            "/api/demo/rebuild", json={"author": "api-test"}
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["revision"], 2)
        self.assertTrue(result.json()["replay_verified"])
        history = self.client.get("/api/history").json()
        self.assertEqual(len(history["deltas"]), 2)
        self.assertEqual(history["deltas"][-1]["author"], "api-test")

    def test_external_id_delta_updates_style_idempotently(self) -> None:
        scene = self.client.get("/api/scene").json()
        feature_id = "fragment:fragment-A"
        payload = {
            "delta_id": "api-style-1",
            "base_revision": scene["revision"],
            "new_revision": scene["revision"] + 1,
            "base_hash": scene["hash"],
            "author": "cartographer",
            "operations": [
                {
                    "op": "style",
                    "feature_id": feature_id,
                    "value": {"review": "confirmed", "stroke": "#204f45"},
                }
            ],
        }
        first = self.client.post("/api/deltas", json=payload)
        retry = self.client.post("/api/deltas", json=payload)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(retry.status_code, 200)
        updated = self.client.get("/api/scene").json()
        self.assertEqual(updated["revision"], 2)
        self.assertEqual(
            updated["features"][feature_id]["style"]["review"], "confirmed"
        )

    def test_stale_delta_is_rejected(self) -> None:
        result = self.client.post(
            "/api/deltas",
            json={
                "delta_id": "stale-1",
                "base_revision": 0,
                "new_revision": 1,
                "author": "stale-client",
                "operations": [
                    {
                        "op": "style",
                        "feature_id": "fragment:fragment-A",
                        "value": {"stroke": "#000000"},
                    }
                ],
            },
        )
        self.assertEqual(result.status_code, 409)
        self.assertIn("base revision", result.json()["detail"])


if __name__ == "__main__":
    unittest.main()

