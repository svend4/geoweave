"""Packaging, reference, canonical-hash, and replay checks for draft contracts.

This standard-library test deliberately does not replace a Draft 2020-12 JSON
Schema validator. The fixture manifest records which instances a conforming
validator must accept or reject.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts" / "evidence" / "v0.1"
SCHEMAS = CONTRACT / "schemas"
FIXTURES = CONTRACT / "fixtures"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_json(value) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def object_hash(schema_name: str, value) -> str:
    payload = (
        f"evidence-contracts/0.1/{schema_name}".encode("utf-8")
        + b"\x00"
        + canonical_json(value).encode("utf-8")
    )
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def refs(value):
    if isinstance(value, dict):
        if "$ref" in value:
            yield value["$ref"]
        for item in value.values():
            yield from refs(item)
    elif isinstance(value, list):
        for item in value:
            yield from refs(item)


class EvidenceContractFixtureTests(unittest.TestCase):
    def test_schema_ids_and_references_are_resolvable(self) -> None:
        schema_files = sorted(SCHEMAS.glob("*.schema.json"))
        self.assertEqual(13, len(schema_files))
        seen_ids: set[str] = set()
        for schema_file in schema_files:
            schema = load(schema_file)
            schema_id = schema["$id"]
            self.assertNotIn(schema_id, seen_ids)
            seen_ids.add(schema_id)
            self.assertEqual(
                "https://json-schema.org/draft/2020-12/schema",
                schema["$schema"],
            )
            for ref in refs(schema):
                file_part, _, fragment = ref.partition("#")
                target_file = schema_file if not file_part else SCHEMAS / file_part
                self.assertTrue(target_file.is_file(), ref)
                if fragment.startswith("/$defs/"):
                    target = load(target_file)
                    definition = fragment.removeprefix("/$defs/")
                    self.assertIn(definition, target.get("$defs", {}), ref)

    def test_fixture_manifest_paths_are_bounded_and_exist(self) -> None:
        manifest = load(FIXTURES / "manifest.json")
        self.assertEqual(28, len(manifest["cases"]))
        ids = [case["id"] for case in manifest["cases"]]
        self.assertEqual(len(ids), len(set(ids)))
        contract_root = CONTRACT.resolve()
        for case in manifest["cases"]:
            fixture = (CONTRACT / case["path"]).resolve()
            self.assertTrue(fixture.is_relative_to(contract_root), case["id"])
            self.assertTrue(fixture.is_file(), case["id"])
            load(fixture)
            if "schema" in case:
                schema = (CONTRACT / case["schema"]).resolve()
                self.assertTrue(schema.is_relative_to(contract_root), case["id"])
                self.assertTrue(schema.is_file(), case["id"])

    def test_canonical_golden_case(self) -> None:
        case = load(FIXTURES / "canonical-json" / "basic.json")
        self.assertEqual(case["expected_canonical"], canonical_json(case["input"]))
        schema_name = case["domain"].rsplit("/", 1)[-1]
        self.assertEqual(case["expected_hash"], object_hash(schema_name, case["input"]))

    def test_replay_fixture_hashes_are_self_consistent(self) -> None:
        case = load(FIXTURES / "replay" / "basic-flow.json")
        initial_hash = object_hash("evidence-snapshot", case["initial_snapshot"])
        result_hash = object_hash("evidence-snapshot", case["expected_snapshot"])
        self.assertEqual(case["expected_initial_hash"], initial_hash)
        self.assertEqual(case["expected_result_hash"], result_hash)
        self.assertEqual(case["delta"]["parents"][0]["snapshot_hash"], initial_hash)
        self.assertEqual(case["delta"]["result_snapshot_hash"], result_hash)
        self.assertEqual(1, case["expected_revision_after_duplicate_delta"])
        self.assertEqual(1, case["expected_history_count_after_duplicate_delta"])

    def test_semantic_invalid_fixtures_exercise_the_named_conflict(self) -> None:
        replay = load(FIXTURES / "replay" / "basic-flow.json")
        stale = load(FIXTURES / "invalid" / "semantic-stale-base.json")
        self.assertNotEqual(
            stale["parents"][0]["snapshot_hash"], replay["expected_initial_hash"]
        )
        reuse = load(FIXTURES / "invalid" / "semantic-delta-id-reuse.json")
        self.assertEqual(reuse["original"]["delta_id"], reuse["conflicting"]["delta_id"])
        self.assertNotEqual(canonical_json(reuse["original"]), canonical_json(reuse["conflicting"]))
        bad_result = load(FIXTURES / "invalid" / "semantic-result-hash-mismatch.json")
        self.assertNotEqual(bad_result["result_snapshot_hash"], replay["expected_result_hash"])
        downgrade = load(FIXTURES / "invalid" / "semantic-security-downgrade.json")
        self.assertEqual("confidential", downgrade["source"]["security"]["classification"])
        self.assertEqual("public", downgrade["derived"]["security"]["classification"])

    def test_bundle_fixture_entry_hashes(self) -> None:
        bundle_root = FIXTURES / "bundle" / "basic"
        manifest = load(bundle_root / "manifest.json")
        for entry in manifest["entries"]:
            payload = (bundle_root / entry["path"]).read_bytes()
            self.assertEqual(entry["byte_size"], len(payload))
            self.assertEqual(
                entry["content_hash"],
                "sha256:" + hashlib.sha256(payload).hexdigest(),
            )

    def test_extension_fixture_is_namespaced_and_preserved(self) -> None:
        fixture = load(FIXTURES / "valid" / "source-artifact-extension.json")
        self.assertEqual(
            {"future_field": "preserve-me", "version": 1},
            fixture["extensions"]["example.org/fixture"],
        )


if __name__ == "__main__":
    unittest.main()
