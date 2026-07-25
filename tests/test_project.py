from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from geoweave.assembly import assemble_fragments
from geoweave.cli import command_assemble
from geoweave.demo_data import DEMO_CRS, make_demo_fragments
from geoweave.matching import MatchingConfig
from geoweave.models import canonical_data
from geoweave.project import EvidenceAtlas


class EvidenceAtlasIntegrationTests(unittest.TestCase):
    def test_demo_enforces_safe_assembly_floor_and_replays(self) -> None:
        fragments, truth = make_demo_fragments()
        with patch(
            "geoweave.project.assemble_fragments",
            wraps=assemble_fragments,
        ) as assembler:
            atlas = EvidenceAtlas(
                fragments,
                truth=truth,
                matching_config=MatchingConfig(min_confidence=0.0),
            )

        self.assertEqual(assembler.call_args.kwargs["min_confidence"], 0.70)
        assembly = atlas.assembly_payload()
        self.assertTrue(assembly["verification"]["valid"])
        self.assertEqual(assembly["verification"]["placed_count"], 6)
        self.assertEqual(assembly["verification"]["overlaps"], [])
        self.assertEqual(len(assembly["hypotheses"]), 28)
        self.assertEqual(
            sum(item["accepted"] for item in assembly["hypotheses"]), 5
        )
        self.assertTrue(atlas.history_payload()["replay_verified"])

        first_revision = atlas.scene_payload()["revision"]
        atlas.rebuild(author="integration-test")
        history = atlas.history_payload()
        self.assertEqual(history["current_revision"], first_revision + 1)
        self.assertEqual(len(history["deltas"]), 2)
        self.assertTrue(history["replay_verified"])

    def test_manifest_cli_writes_complete_evidence_bundle(self) -> None:
        fragments, _truth = make_demo_fragments()
        payload = {
            "scene_id": "manifest-test",
            "crs": DEMO_CRS,
            "fragments": [canonical_data(fragment) for fragment in fragments],
        }
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            root = Path(temp)
            manifest = root / "fragments.json"
            output = root / "result"
            manifest.write_text(
                json.dumps(payload, ensure_ascii=False),
                encoding="utf-8",
            )
            result = command_assemble(
                argparse.Namespace(input=str(manifest), output=str(output))
            )

            self.assertEqual(result, 0)
            scene = json.loads((output / "scene.json").read_text(encoding="utf-8"))
            assembly = json.loads(
                (output / "assembly.json").read_text(encoding="utf-8")
            )
            history = json.loads(
                (output / "history.json").read_text(encoding="utf-8")
            )
            self.assertEqual(scene["scene_id"], "manifest-test")
            self.assertEqual(set(scene["assets"]), {item.id for item in fragments})
            self.assertTrue(assembly["verification"]["valid"])
            self.assertEqual(assembly["verification"]["placed_count"], 6)
            self.assertTrue(history["replay_verified"])


if __name__ == "__main__":
    unittest.main()

