"""Executable conformance tests for the experimental evidence kernel.

The tests intentionally use only the Python standard library and the published
contract fixtures.  They exercise the domain-neutral mechanics: canonical
encoding, atomic delta application, idempotency, forks, conservative merges,
and deterministic replay.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import unittest

from evidence_kernel_ref.codec import CanonicalCodec
from evidence_kernel_ref.errors import (
    AuthorizationError,
    CanonicalizationError,
    DeltaIdReuseError,
    HashMismatchError,
    MergeConflictError,
    ReferenceError,
    ReplayResultError,
    SchemaError,
    SecurityDowngradeError,
    StaleBaseError,
)
from evidence_kernel_ref.store import EvidenceStore, RevisionRecord


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "contracts" / "evidence" / "v0.1" / "fixtures"


def load(relative_path: str):
    return json.loads((FIXTURES / relative_path).read_text(encoding="utf-8"))


class CanonicalCodecTests(unittest.TestCase):
    def setUp(self) -> None:
        self.codec = CanonicalCodec()

    def test_golden_contract_fixture(self) -> None:
        case = load("canonical-json/basic.json")
        schema_name = case["domain"].rsplit("/", 1)[-1]
        self.assertEqual(
            case["expected_canonical"],
            self.codec.canonical_json(case["input"]),
        )
        self.assertEqual(
            case["expected_hash"],
            self.codec.document_hash(case["input"], schema_name=schema_name),
        )

    def test_rfc_8785_primitive_sample(self) -> None:
        value = {
            "numbers": [
                333333333.33333329,
                1e30,
                4.50,
                2e-3,
                1e-27,
            ],
            "string": "\u20ac$\u000f\nA'B\"\\\"/",
            "literals": [None, True, False],
        }
        expected = (
            "{\"literals\":[null,true,false],"
            "\"numbers\":[333333333.3333333,1e+30,4.5,0.002,1e-27],"
            "\"string\":\"\u20ac$\\u000f\\nA'B\\\"\\\\\\\"/\"}"
        )
        self.assertEqual(expected, self.codec.canonical_json(value))

    def test_utf16_property_order(self) -> None:
        values = {
            "\u20ac": "euro",
            "\r": "carriage-return",
            "\ufb33": "hebrew-presentation-form",
            "1": "digit",
            "\U0001f600": "emoji",
            "\u0080": "control",
            "\u00f6": "latin",
        }
        pairs = json.loads(
            self.codec.canonical_json(values),
            object_pairs_hook=lambda items: items,
        )
        self.assertEqual(
            ["\r", "1", "\u0080", "\u00f6", "\u20ac", "\U0001f600", "\ufb33"],
            [key for key, _ in pairs],
        )

    def test_equivalent_key_order_has_identical_bytes_and_hash(self) -> None:
        first = {"schema": "claim/0.1", "b": 2, "a": 1}
        second = {"a": 1, "schema": "claim/0.1", "b": 2}
        self.assertEqual(
            self.codec.canonical_bytes(first),
            self.codec.canonical_bytes(second),
        )
        self.assertEqual(
            self.codec.document_hash(first),
            self.codec.document_hash(second),
        )

    def test_rejects_duplicate_keys_non_finite_numbers_and_lone_surrogates(
        self,
    ) -> None:
        invalid_values = [
            lambda: self.codec.loads('{"a":1,"a":2}'),
            lambda: self.codec.loads('{"x":NaN}'),
            lambda: self.codec.canonical_bytes(float("inf")),
            lambda: self.codec.canonical_bytes("\ud800"),
            lambda: self.codec.canonical_bytes(2**53 + 1),
        ]
        for operation in invalid_values:
            with self.subTest(operation=operation):
                with self.assertRaises(CanonicalizationError):
                    operation()

    def test_wire_json_is_utf8_only(self) -> None:
        utf16_le = bytes.fromhex("fffe7b002200610022003a0031007d00")
        with self.assertRaises(CanonicalizationError):
            self.codec.loads(utf16_le)
        self.assertEqual({"a": 1}, self.codec.loads(b'{"a":1}'))

    def test_binary64_threshold_spellings(self) -> None:
        self.assertEqual("0", self.codec.canonical_json(-0.0))
        self.assertEqual("0.000001", self.codec.canonical_json(1e-6))
        self.assertEqual("1e-7", self.codec.canonical_json(1e-7))
        self.assertEqual(
            "100000000000000000000",
            self.codec.canonical_json(1e20),
        )
        self.assertEqual("1e+21", self.codec.canonical_json(1e21))
        self.assertEqual(
            "1152921504606847000",
            self.codec.canonical_json(2**60),
        )
        self.assertEqual(
            "295147905179352830000",
            self.codec.canonical_json(295147905179352825856),
        )


class EvidenceStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.codec = CanonicalCodec()
        self.replay_case = load("replay/basic-flow.json")
        self.initial_objects = [
            load("valid/source-artifact.json"),
            load("valid/observation.json"),
        ]

    def new_store(self) -> tuple[EvidenceStore, RevisionRecord]:
        store = EvidenceStore(codec=self.codec)
        record = store.register_initial(
            self.replay_case["initial_snapshot"],
            objects=self.initial_objects,
        )
        return store, record

    def commit_basic(self) -> tuple[EvidenceStore, RevisionRecord]:
        store, initial = self.new_store()
        receipt = store.commit(
            self.replay_case["delta"],
            expected_head=initial.snapshot_hash,
            client_request_id="request:basic",
            actor_id="actor:test",
        )
        return store, store.get_head(receipt.branch_id)

    def parent_ref(self, record: RevisionRecord) -> dict[str, object]:
        return {
            "branch_id": record.branch_id,
            "revision": record.revision,
            "snapshot_hash": record.snapshot_hash,
        }

    def put_claim(
        self,
        logical_id: str,
        *,
        literal: str,
        op_id: str,
    ) -> tuple[dict[str, object], str]:
        claim = deepcopy(
            self.replay_case["delta"]["operations"][0]["value"]
        )
        claim["claim_id"] = logical_id
        claim["object"]["literal"] = literal
        version_id = self.codec.document_hash(claim)
        return (
            {
                "op_id": op_id,
                "kind": "put-version",
                "logical_id": logical_id,
                "object_type": "claim",
                "schema_ref": "claim/0.1",
                "version_id": version_id,
                "value": claim,
            },
            version_id,
        )

    def make_delta(
        self,
        *,
        delta_id: str,
        branch_id: str,
        parents: list[RevisionRecord],
        operations: list[dict[str, object]],
        result_heads: dict[str, str],
        created_at: str,
        retired: list[str] | None = None,
    ) -> tuple[dict[str, object], dict[str, object]]:
        revision = max(parent.revision for parent in parents) + 1
        security = {
            "classification": "public",
            "labels": ["test"],
        }
        snapshot = {
            "schema": "evidence-snapshot/0.1",
            "project_id": "project:demo-contract",
            "branch_id": branch_id,
            "revision": revision,
            "parent_snapshot_hashes": sorted(
                parent.snapshot_hash for parent in parents
            ),
            "object_heads": dict(sorted(result_heads.items())),
            "retired_logical_ids": sorted(retired or []),
            "created_at": created_at,
            "security": security,
        }
        delta = {
            "schema": "evidence-delta/0.1",
            "delta_id": delta_id,
            "project_id": "project:demo-contract",
            "branch_id": branch_id,
            "parents": [self.parent_ref(parent) for parent in parents],
            "new_revision": revision,
            "operations": operations,
            "affected_claim_ids": sorted(
                {
                    str(operation["logical_id"])
                    for operation in operations
                    if operation["kind"] in {"put-version", "retire"}
                    and str(operation["logical_id"]).startswith("claim:")
                }
            ),
            "source_artifact_digests": [],
            "producer": deepcopy(self.replay_case["delta"]["producer"]),
            "verification_result_ids": [],
            "created_at": created_at,
            "result_snapshot_hash": self.codec.document_hash(snapshot),
            "security": security,
            "signature": None,
        }
        return delta, snapshot

    def test_basic_fixture_is_atomic_replayable_and_does_not_mutate_input(
        self,
    ) -> None:
        store, initial = self.new_store()
        delta = deepcopy(self.replay_case["delta"])
        original_delta = deepcopy(delta)
        receipt = store.commit(
            delta,
            expected_head=initial.snapshot_hash,
            client_request_id="request:basic",
            actor_id="actor:test",
        )
        self.assertEqual(self.replay_case["expected_result_hash"], receipt.snapshot_hash)
        self.assertEqual(
            self.replay_case["expected_unsigned_delta_fingerprint"],
            receipt.delta_fingerprint,
        )
        self.assertEqual(self.replay_case["expected_snapshot"], store.get_snapshot(branch_id="branch:main"))
        self.assertEqual(original_delta, delta)
        self.assertEqual(
            self.replay_case["expected_snapshot"],
            store.replay(snapshot_hash=receipt.snapshot_hash),
        )

    def test_exact_request_and_delta_retries_are_idempotent(self) -> None:
        store, initial = self.new_store()
        first = store.commit(
            self.replay_case["delta"],
            expected_head=initial.snapshot_hash,
            client_request_id="request:one",
            actor_id="actor:test",
        )
        request_retry = store.commit(
            self.replay_case["delta"],
            expected_head=initial.snapshot_hash,
            client_request_id="request:one",
            actor_id="actor:test",
        )
        delta_retry = store.commit(
            self.replay_case["delta"],
            expected_head=initial.snapshot_hash,
            client_request_id="request:two",
            actor_id="actor:test",
        )
        self.assertFalse(first.idempotent)
        self.assertTrue(request_retry.idempotent)
        self.assertTrue(delta_retry.idempotent)
        self.assertEqual(first.snapshot_hash, request_retry.snapshot_hash)
        self.assertEqual(first.snapshot_hash, delta_retry.snapshot_hash)
        self.assertEqual(("delta:demo-001",), store.history("branch:main"))

    def test_request_and_delta_id_reuse_with_other_content_is_rejected(
        self,
    ) -> None:
        store, initial = self.new_store()
        store.commit(
            self.replay_case["delta"],
            expected_head=initial.snapshot_hash,
            client_request_id="request:one",
            actor_id="actor:test",
        )
        changed = deepcopy(self.replay_case["delta"])
        changed["created_at"] = "2026-07-24T12:07:01Z"
        with self.assertRaises(DeltaIdReuseError):
            store.commit(
                changed,
                expected_head=initial.snapshot_hash,
                client_request_id="request:one",
                actor_id="actor:test",
            )
        with self.assertRaises(DeltaIdReuseError):
            store.commit(
                changed,
                expected_head=initial.snapshot_hash,
                client_request_id="request:other",
                actor_id="actor:test",
            )
        self.assertEqual(("delta:demo-001",), store.history("branch:main"))

    def test_invalid_delta_failures_leave_head_and_history_unchanged(self) -> None:
        cases = [
            (
                load("invalid/semantic-stale-base.json"),
                StaleBaseError,
            ),
            (
                load("invalid/semantic-result-hash-mismatch.json"),
                ReplayResultError,
            ),
        ]
        for delta, error_type in cases:
            with self.subTest(error=error_type.__name__):
                store, initial = self.new_store()
                before = store.get_snapshot(branch_id="branch:main")
                with self.assertRaises(error_type):
                    store.commit(
                        delta,
                        expected_head=initial.snapshot_hash,
                        client_request_id=f"request:{error_type.__name__}",
                        actor_id="actor:test",
                    )
                self.assertEqual(initial, store.get_head("branch:main"))
                self.assertEqual(before, store.get_snapshot(branch_id="branch:main"))
                self.assertEqual((), store.history("branch:main"))

    def test_hash_and_reference_failures_are_atomic(self) -> None:
        mutations = []

        bad_hash = deepcopy(self.replay_case["delta"])
        bad_hash["delta_id"] = "delta:bad-version-hash"
        bad_hash["operations"][0]["version_id"] = "sha256:" + "0" * 64
        mutations.append((bad_hash, HashMismatchError))

        missing_ref = deepcopy(self.replay_case["delta"])
        missing_ref["delta_id"] = "delta:missing-reference"
        relation_operation = missing_ref["operations"][1]
        relation_operation["relation"]["source"]["id"] = "observation:missing"
        relation_operation["version_id"] = self.codec.document_hash(
            relation_operation["relation"]
        )
        mutations.append((missing_ref, ReferenceError))

        for delta, error_type in mutations:
            with self.subTest(error=error_type.__name__):
                store, initial = self.new_store()
                with self.assertRaises(error_type):
                    store.commit(
                        delta,
                        expected_head=initial.snapshot_hash,
                        client_request_id=f"request:{error_type.__name__}",
                        actor_id="actor:test",
                    )
                self.assertEqual(initial.snapshot_hash, store.get_head("branch:main").snapshot_hash)
                self.assertEqual((), store.history("branch:main"))

    def test_explicit_security_downgrade_is_rejected(self) -> None:
        store, initial = self.new_store()
        source = deepcopy(load("valid/source-artifact.json"))
        source["artifact_id"] = "artifact:secret"
        source["security"]["classification"] = "confidential"
        observation = deepcopy(load("valid/observation.json"))
        observation["observation_id"] = "observation:unsafe"
        observation["source_artifact_id"] = "artifact:secret"
        observation["security"]["classification"] = "public"
        source_version = self.codec.document_hash(source)
        observation_version = self.codec.document_hash(observation)
        operations = [
            {
                "op_id": "op:put-secret",
                "kind": "put-version",
                "logical_id": "artifact:secret",
                "object_type": "source-artifact",
                "schema_ref": "source-artifact/0.1",
                "version_id": source_version,
                "value": source,
            },
            {
                "op_id": "op:put-unsafe-observation",
                "kind": "put-version",
                "logical_id": "observation:unsafe",
                "object_type": "observation",
                "schema_ref": "observation/0.1",
                "version_id": observation_version,
                "value": observation,
            },
        ]
        heads = dict(self.replay_case["initial_snapshot"]["object_heads"])
        heads["artifact:secret"] = source_version
        heads["observation:unsafe"] = observation_version
        delta, _ = self.make_delta(
            delta_id="delta:security-downgrade",
            branch_id="branch:main",
            parents=[initial],
            operations=operations,
            result_heads=heads,
            created_at="2026-07-24T13:00:00Z",
        )
        with self.assertRaises(SecurityDowngradeError):
            store.commit(
                delta,
                expected_head=initial.snapshot_hash,
                client_request_id="request:security",
                actor_id="actor:test",
            )
        self.assertEqual(initial.snapshot_hash, store.get_head("branch:main").snapshot_hash)

    def test_fork_isolated_from_main_and_replays(self) -> None:
        store, main = self.commit_basic()
        main_snapshot = store.get_snapshot(branch_id="branch:main")
        fork = store.create_branch(
            "branch:review",
            from_branch="branch:main",
            expected_source_head=main.snapshot_hash,
            created_at="2026-07-24T13:10:00Z",
        )
        operation, version_id = self.put_claim(
            "claim:review-note",
            literal="review",
            op_id="op:review-claim",
        )
        review_heads = dict(main_snapshot["object_heads"])
        review_heads["claim:review-note"] = version_id
        delta, expected = self.make_delta(
            delta_id="delta:review-001",
            branch_id="branch:review",
            parents=[fork],
            operations=[operation],
            result_heads=review_heads,
            created_at="2026-07-24T13:11:00Z",
        )
        receipt = store.commit(
            delta,
            expected_head=fork.snapshot_hash,
            client_request_id="request:review",
            actor_id="actor:test",
        )
        self.assertNotIn(
            "claim:review-note",
            store.get_snapshot(branch_id="branch:main")["object_heads"],
        )
        self.assertEqual(expected, store.get_snapshot(branch_id="branch:review"))
        self.assertEqual(
            expected,
            store.replay(snapshot_hash=receipt.snapshot_hash),
        )
        self.assertEqual(
            main_snapshot,
            store.replay(snapshot_hash=main.snapshot_hash),
        )

    def test_conflict_free_merge_is_parent_order_independent(self) -> None:
        store, main = self.commit_basic()
        main_heads = store.get_snapshot(branch_id="branch:main")["object_heads"]
        branch_a = store.create_branch(
            "branch:a",
            from_branch="branch:main",
            expected_source_head=main.snapshot_hash,
            created_at="2026-07-24T13:20:00Z",
        )
        branch_b = store.create_branch(
            "branch:b",
            from_branch="branch:main",
            expected_source_head=main.snapshot_hash,
            created_at="2026-07-24T13:20:01Z",
        )

        operation_a, version_a = self.put_claim(
            "claim:a",
            literal="A",
            op_id="op:claim-a",
        )
        heads_a = dict(main_heads)
        heads_a["claim:a"] = version_a
        delta_a, _ = self.make_delta(
            delta_id="delta:a",
            branch_id="branch:a",
            parents=[branch_a],
            operations=[operation_a],
            result_heads=heads_a,
            created_at="2026-07-24T13:21:00Z",
        )
        store.commit(
            delta_a,
            expected_head=branch_a.snapshot_hash,
            client_request_id="request:a",
            actor_id="actor:test",
        )
        head_a = store.get_head("branch:a")

        operation_b, version_b = self.put_claim(
            "claim:b",
            literal="B",
            op_id="op:claim-b",
        )
        heads_b = dict(main_heads)
        heads_b["claim:b"] = version_b
        delta_b, _ = self.make_delta(
            delta_id="delta:b",
            branch_id="branch:b",
            parents=[branch_b],
            operations=[operation_b],
            result_heads=heads_b,
            created_at="2026-07-24T13:21:01Z",
        )
        store.commit(
            delta_b,
            expected_head=branch_b.snapshot_hash,
            client_request_id="request:b",
            actor_id="actor:test",
        )
        head_b = store.get_head("branch:b")

        merged_heads = dict(heads_a)
        merged_heads.update(heads_b)
        merge_operation = {
            "op_id": "op:merge",
            "kind": "merge-branch",
            "branch_id": "branch:a",
            "parent_heads": [
                self.parent_ref(head_a),
                self.parent_ref(head_b),
            ],
            "conflict_ids": [],
        }
        merge_delta, expected = self.make_delta(
            delta_id="delta:merge-clean",
            branch_id="branch:a",
            parents=[head_a, head_b],
            operations=[merge_operation],
            result_heads=merged_heads,
            created_at="2026-07-24T13:22:00Z",
        )
        known_versions = {
            version_id: store.get_version(version_id)
            for version_id in set(heads_a.values()) | set(heads_b.values())
        }
        context_a = {
            version_id: known_versions[version_id]
            for version_id in set(heads_a.values())
        }
        context_b = {
            version_id: known_versions[version_id]
            for version_id in set(heads_b.values())
        }
        parent_snapshots = [
            store.get_snapshot(snapshot_hash=head_a.snapshot_hash),
            store.get_snapshot(snapshot_hash=head_b.snapshot_hash),
        ]
        with self.assertRaises(SchemaError):
            store.verifier.verify(
                merge_delta,
                parent_snapshots=parent_snapshots,
                known_versions=known_versions,
            )
        with self.assertRaises(ReferenceError):
            store.verifier.verify(
                merge_delta,
                parent_snapshots=parent_snapshots,
                known_versions=known_versions,
                parent_known_versions=[context_b, context_b],
            )
        unreachable_value = {
            "schema": "research.tile/1.0",
            "payload": {"selector": "unreachable"},
        }
        unreachable_version = self.codec.document_hash(unreachable_value)
        polluted_versions = dict(known_versions)
        polluted_versions[unreachable_version] = unreachable_value
        with self.assertRaises(ReferenceError):
            store.verifier.verify(
                merge_delta,
                parent_snapshots=parent_snapshots,
                known_versions=polluted_versions,
                parent_known_versions=[context_a, context_b],
            )
        forward = store.verifier.verify(
            merge_delta,
            parent_snapshots=parent_snapshots,
            known_versions=known_versions,
            parent_known_versions=[context_a, context_b],
        )
        reversed_delta = deepcopy(merge_delta)
        reversed_delta["parents"].reverse()
        reverse = store.verifier.verify(
            reversed_delta,
            parent_snapshots=[
                store.get_snapshot(snapshot_hash=head_b.snapshot_hash),
                store.get_snapshot(snapshot_hash=head_a.snapshot_hash),
            ],
            known_versions=known_versions,
            parent_known_versions=[context_b, context_a],
        )
        self.assertEqual(forward.snapshot_hash, reverse.snapshot_hash)

        old_b_hash = head_b.snapshot_hash
        receipt = store.commit(
            merge_delta,
            expected_head=head_a.snapshot_hash,
            client_request_id="request:merge-clean",
            actor_id="actor:test",
        )
        self.assertEqual(expected, store.get_snapshot(branch_id="branch:a"))
        self.assertEqual(old_b_hash, store.get_head("branch:b").snapshot_hash)
        self.assertEqual(
            expected,
            store.replay(snapshot_hash=receipt.snapshot_hash),
        )

    def test_unresolved_merge_conflict_changes_neither_branch(self) -> None:
        store, main = self.commit_basic()
        main_heads = store.get_snapshot(branch_id="branch:main")["object_heads"]
        left = store.create_branch(
            "branch:left",
            from_branch="branch:main",
            expected_source_head=main.snapshot_hash,
            created_at="2026-07-24T13:30:00Z",
        )
        right = store.create_branch(
            "branch:right",
            from_branch="branch:main",
            expected_source_head=main.snapshot_hash,
            created_at="2026-07-24T13:30:01Z",
        )

        for branch, parent, literal in (
            ("branch:left", left, "81"),
            ("branch:right", right, "82"),
        ):
            operation, version_id = self.put_claim(
                "claim:demo-temperature-limit",
                literal=literal,
                op_id=f"op:{branch}",
            )
            heads = dict(main_heads)
            heads["claim:demo-temperature-limit"] = version_id
            delta, _ = self.make_delta(
                delta_id=f"delta:{branch}",
                branch_id=branch,
                parents=[parent],
                operations=[operation],
                result_heads=heads,
                created_at=f"2026-07-24T13:31:0{1 if branch.endswith('left') else 2}Z",
            )
            store.commit(
                delta,
                expected_head=parent.snapshot_hash,
                client_request_id=f"request:{branch}",
                actor_id="actor:test",
            )

        left_head = store.get_head("branch:left")
        right_head = store.get_head("branch:right")
        merge_operation = {
            "op_id": "op:merge-conflict",
            "kind": "merge-branch",
            "branch_id": "branch:left",
            "parent_heads": [
                self.parent_ref(left_head),
                self.parent_ref(right_head),
            ],
            "conflict_ids": ["claim:demo-temperature-limit"],
        }
        conflict_delta, _ = self.make_delta(
            delta_id="delta:merge-conflict",
            branch_id="branch:left",
            parents=[left_head, right_head],
            operations=[merge_operation],
            result_heads={},
            created_at="2026-07-24T13:32:00Z",
        )
        left_history = store.history("branch:left")
        right_history = store.history("branch:right")
        with self.assertRaises(MergeConflictError):
            store.commit(
                conflict_delta,
                expected_head=left_head.snapshot_hash,
                client_request_id="request:merge-conflict",
                actor_id="actor:test",
            )
        self.assertEqual(left_head, store.get_head("branch:left"))
        self.assertEqual(right_head, store.get_head("branch:right"))
        self.assertEqual(left_history, store.history("branch:left"))
        self.assertEqual(right_history, store.history("branch:right"))


    def test_active_graph_cannot_be_left_with_a_dangling_reference(self) -> None:
        store, main = self.commit_basic()
        snapshot = store.get_snapshot(branch_id="branch:main")
        heads = dict(snapshot["object_heads"])
        heads.pop("claim:demo-temperature-limit")
        delta, _ = self.make_delta(
            delta_id="delta:retire-referenced-claim",
            branch_id="branch:main",
            parents=[main],
            operations=[
                {
                    "op_id": "op:retire-referenced-claim",
                    "kind": "retire",
                    "logical_id": "claim:demo-temperature-limit",
                    "reason": "negative invariant test",
                }
            ],
            result_heads=heads,
            retired=["claim:demo-temperature-limit"],
            created_at="2026-07-24T13:40:00Z",
        )
        with self.assertRaises(ReferenceError):
            store.commit(
                delta,
                expected_head=main.snapshot_hash,
                client_request_id="request:retire-referenced",
                actor_id="actor:test",
            )
        self.assertEqual(main, store.get_head("branch:main"))

    def test_operation_identity_and_merge_metadata_are_bound(self) -> None:
        store, main = self.commit_basic()
        operation, _ = self.put_claim(
            "claim:alias",
            literal="identity",
            op_id="op:identity-mismatch",
        )
        operation["value"]["claim_id"] = "claim:embedded-other"
        operation["version_id"] = self.codec.document_hash(operation["value"])
        heads = dict(store.get_snapshot(branch_id="branch:main")["object_heads"])
        heads["claim:alias"] = operation["version_id"]
        delta, _ = self.make_delta(
            delta_id="delta:identity-mismatch",
            branch_id="branch:main",
            parents=[main],
            operations=[operation],
            result_heads=heads,
            created_at="2026-07-24T13:41:00Z",
        )
        with self.assertRaises(SchemaError):
            store.commit(
                delta,
                expected_head=main.snapshot_hash,
                client_request_id="request:identity-mismatch",
                actor_id="actor:test",
            )

        left = store.create_branch(
            "branch:metadata-left",
            from_branch="branch:main",
            expected_source_head=main.snapshot_hash,
            created_at="2026-07-24T13:42:00Z",
        )
        right = store.create_branch(
            "branch:metadata-right",
            from_branch="branch:main",
            expected_source_head=main.snapshot_hash,
            created_at="2026-07-24T13:42:01Z",
        )
        merge_operation = {
            "op_id": "op:metadata-merge",
            "kind": "merge-branch",
            "branch_id": "branch:wrong-target",
            "parent_heads": [self.parent_ref(left), self.parent_ref(right)],
            "conflict_ids": [],
        }
        merge_delta, _ = self.make_delta(
            delta_id="delta:metadata-merge",
            branch_id="branch:metadata-left",
            parents=[left, right],
            operations=[merge_operation],
            result_heads=dict(
                store.get_snapshot(branch_id="branch:main")["object_heads"]
            ),
            created_at="2026-07-24T13:43:00Z",
        )
        with self.assertRaises(SchemaError):
            store.commit(
                merge_delta,
                expected_head=left.snapshot_hash,
                client_request_id="request:metadata-merge",
                actor_id="actor:test",
            )
        self.assertEqual(left, store.get_head("branch:metadata-left"))
        self.assertEqual(right, store.get_head("branch:metadata-right"))

    def test_target_head_must_be_a_declared_parent(self) -> None:
        store, main = self.commit_basic()
        review = store.create_branch(
            "branch:target-parent",
            from_branch="branch:main",
            expected_source_head=main.snapshot_hash,
            created_at="2026-07-24T13:43:30Z",
        )
        operation, version_id = self.put_claim(
            "claim:unrelated-parent",
            literal="unrelated",
            op_id="op:unrelated-parent",
        )
        heads = dict(store.get_snapshot(branch_id="branch:main")["object_heads"])
        heads["claim:unrelated-parent"] = version_id
        delta, _ = self.make_delta(
            delta_id="delta:unrelated-parent",
            branch_id="branch:target-parent",
            parents=[main],
            operations=[operation],
            result_heads=heads,
            created_at="2026-07-24T13:43:31Z",
        )
        with self.assertRaises(StaleBaseError):
            store.commit(
                delta,
                expected_head=review.snapshot_hash,
                client_request_id="request:unrelated-parent",
                actor_id="actor:test",
            )
        self.assertEqual(review, store.get_head("branch:target-parent"))

    def test_replay_detects_version_and_fork_ancestor_tampering(self) -> None:
        store, main = self.commit_basic()
        source_version = self.replay_case["initial_snapshot"]["object_heads"][
            "artifact:demo-source"
        ]
        corrupt_source = deepcopy(self.initial_objects[0])
        corrupt_source["byte_size"] += 1
        store._versions[source_version] = self.codec.canonical_bytes(corrupt_source)
        with self.assertRaises(HashMismatchError):
            store.replay(snapshot_hash=main.snapshot_hash)

        store, main = self.commit_basic()
        fork = store.create_branch(
            "branch:tamper-check",
            from_branch="branch:main",
            expected_source_head=main.snapshot_hash,
            created_at="2026-07-24T13:44:00Z",
        )
        corrupt_parent = store.get_snapshot(branch_id="branch:main")
        corrupt_parent["created_at"] = "2026-07-24T13:44:01Z"
        store._snapshots[main.snapshot_hash] = self.codec.canonical_bytes(
            corrupt_parent
        )
        with self.assertRaises(HashMismatchError):
            store.replay(snapshot_hash=fork.snapshot_hash)

    def test_compare_and_swap_allows_exactly_one_winner(self) -> None:
        store, initial = self.new_store()
        base_heads = dict(self.replay_case["initial_snapshot"]["object_heads"])
        candidates = []
        for index, suffix in enumerate(("one", "two"), start=1):
            operation, version_id = self.put_claim(
                f"claim:{suffix}", literal=suffix, op_id=f"op:{suffix}"
            )
            heads = dict(base_heads)
            heads[f"claim:{suffix}"] = version_id
            delta, _ = self.make_delta(
                delta_id=f"delta:cas-{suffix}",
                branch_id="branch:main",
                parents=[initial],
                operations=[operation],
                result_heads=heads,
                created_at=f"2026-07-24T13:45:0{index}Z",
            )
            candidates.append((suffix, delta, version_id))

        def attempt(candidate):
            suffix, delta, version_id = candidate
            try:
                receipt = store.commit(
                    delta,
                    expected_head=initial.snapshot_hash,
                    client_request_id=f"request:cas-{suffix}",
                    actor_id=f"actor:{suffix}",
                )
                return ("committed", receipt.delta_id, version_id)
            except StaleBaseError:
                return ("stale", delta["delta_id"], version_id)

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(attempt, candidates))
        self.assertEqual(1, sum(item[0] == "committed" for item in outcomes))
        self.assertEqual(1, sum(item[0] == "stale" for item in outcomes))
        self.assertEqual(1, len(store.history("branch:main")))
        losing_version = next(
            version_id
            for status, _, version_id in outcomes
            if status == "stale"
        )
        with self.assertRaises(ReferenceError):
            store.get_version(losing_version)

    def test_tenant_state_and_idempotency_are_isolated(self) -> None:
        store = EvidenceStore(codec=self.codec)
        initial_a = store.register_initial(
            self.replay_case["initial_snapshot"],
            objects=self.initial_objects,
            tenant_id="tenant:a",
        )
        initial_b = store.register_initial(
            self.replay_case["initial_snapshot"],
            objects=self.initial_objects,
            tenant_id="tenant:b",
        )
        self.assertEqual(
            "tenant:a",
            store.get_head("branch:main", tenant_id="tenant:a").tenant_id,
        )
        self.assertEqual(
            "tenant:b",
            store.get_head("branch:main", tenant_id="tenant:b").tenant_id,
        )
        receipt_a = store.commit(
            self.replay_case["delta"],
            expected_head=initial_a.snapshot_hash,
            client_request_id="request:same",
            actor_id="actor:same",
            tenant_id="tenant:a",
        )
        receipt_b = store.commit(
            self.replay_case["delta"],
            expected_head=initial_b.snapshot_hash,
            client_request_id="request:same",
            actor_id="actor:same",
            tenant_id="tenant:b",
        )
        self.assertFalse(receipt_a.idempotent)
        self.assertFalse(receipt_b.idempotent)
        self.assertEqual("tenant:a", receipt_a.tenant_id)
        self.assertEqual("tenant:b", receipt_b.tenant_id)
        for tenant in ("tenant:a", "tenant:b"):
            self.assertEqual(
                ("delta:demo-001",),
                store.history("branch:main", tenant_id=tenant),
            )

    def test_invalid_initial_registration_is_atomic(self) -> None:
        store = EvidenceStore(codec=self.codec)
        invalid = deepcopy(self.replay_case["initial_snapshot"])
        invalid["parent_snapshot_hashes"] = None
        source_version = self.codec.document_hash(self.initial_objects[0])
        with self.assertRaises(SchemaError):
            store.register_initial(invalid, objects=self.initial_objects)
        self.assertEqual((), store.list_branches())
        with self.assertRaises(ReferenceError):
            store.get_version(source_version)

    def test_reference_kind_and_pinned_version_are_verified(self) -> None:
        for mutation, delta_id in (("kind", "delta:wrong-kind"), ("pin", "delta:bad-pin")):
            store, initial = self.new_store()
            delta = deepcopy(self.replay_case["delta"])
            delta["delta_id"] = delta_id
            relation = delta["operations"][1]["relation"]
            if mutation == "kind":
                relation["source"]["kind"] = "claim"
            else:
                relation["source"]["version_id"] = "sha256:" + "f" * 64
            delta["operations"][1]["version_id"] = self.codec.document_hash(
                relation
            )
            with self.subTest(mutation=mutation):
                with self.assertRaises(ReferenceError):
                    store.commit(
                        delta,
                        expected_head=initial.snapshot_hash,
                        client_request_id=f"request:{mutation}",
                        actor_id="actor:test",
                    )
                self.assertEqual(initial, store.get_head("branch:main"))

    def test_source_content_digest_is_immutable_for_logical_identity(self) -> None:
        store, initial = self.new_store()
        source = deepcopy(self.initial_objects[0])
        source["content_hash"] = "sha256:" + "a" * 64
        version_id = self.codec.document_hash(source)
        operation = {
            "op_id": "op:replace-source-bytes",
            "kind": "put-version",
            "logical_id": "artifact:demo-source",
            "object_type": "source-artifact",
            "schema_ref": "source-artifact/0.1",
            "version_id": version_id,
            "value": source,
        }
        heads = dict(self.replay_case["initial_snapshot"]["object_heads"])
        heads["artifact:demo-source"] = version_id
        delta, _ = self.make_delta(
            delta_id="delta:replace-source-bytes",
            branch_id="branch:main",
            parents=[initial],
            operations=[operation],
            result_heads=heads,
            created_at="2026-07-24T13:46:00Z",
        )
        with self.assertRaises(SchemaError):
            store.commit(
                delta,
                expected_head=initial.snapshot_hash,
                client_request_id="request:replace-source-bytes",
                actor_id="actor:test",
            )

    def test_namespaced_domain_payload_roundtrips_without_kernel_semantics(self) -> None:
        store, initial = self.new_store()
        value = {
            "schema": "research.tile/1.0",
            "payload": {"selector": "page:4#xywh=10,20,30,40"},
        }
        version_id = self.codec.document_hash(value)
        operation = {
            "op_id": "op:domain-payload",
            "kind": "put-version",
            "logical_id": "domain:tile-1",
            "object_type": "research-tile",
            "schema_ref": "research.tile/1.0",
            "version_id": version_id,
            "value": value,
        }
        heads = dict(self.replay_case["initial_snapshot"]["object_heads"])
        heads["domain:tile-1"] = version_id
        delta, expected = self.make_delta(
            delta_id="delta:domain-payload",
            branch_id="branch:main",
            parents=[initial],
            operations=[operation],
            result_heads=heads,
            created_at="2026-07-24T13:47:00Z",
        )
        receipt = store.commit(
            delta,
            expected_head=initial.snapshot_hash,
            client_request_id="request:domain-payload",
            actor_id="actor:test",
        )
        self.assertEqual(expected, store.get_snapshot(branch_id="branch:main"))
        self.assertEqual(value, store.get_version(version_id))
        self.assertEqual(expected, store.replay(snapshot_hash=receipt.snapshot_hash))

    def test_logical_identity_keeps_its_schema_family_after_retirement(self) -> None:
        store, initial = self.new_store()
        logical_id = "domain:stable-family"
        first_value = {
            "schema": "research.tile/1.0",
            "payload": {"selector": "page:1"},
        }
        first_version = self.codec.document_hash(first_value)
        first_operation = {
            "op_id": "op:family-first",
            "kind": "put-version",
            "logical_id": logical_id,
            "object_type": "research-tile",
            "schema_ref": "research.tile/1.0",
            "version_id": first_version,
            "value": first_value,
        }
        first_heads = dict(self.replay_case["initial_snapshot"]["object_heads"])
        first_heads[logical_id] = first_version
        first_delta, _ = self.make_delta(
            delta_id="delta:family-first",
            branch_id="branch:main",
            parents=[initial],
            operations=[first_operation],
            result_heads=first_heads,
            created_at="2026-07-24T13:48:00Z",
        )
        store.commit(
            first_delta,
            expected_head=initial.snapshot_hash,
            client_request_id="request:family-first",
            actor_id="actor:test",
        )

        first_head = store.get_head("branch:main")
        retired_heads = dict(first_heads)
        retired_heads.pop(logical_id)
        retire_delta, _ = self.make_delta(
            delta_id="delta:family-retire",
            branch_id="branch:main",
            parents=[first_head],
            operations=[{
                "op_id": "op:family-retire",
                "kind": "retire",
                "logical_id": logical_id,
                "reason": "exercise persistent identity binding",
            }],
            result_heads=retired_heads,
            retired=[logical_id],
            created_at="2026-07-24T13:48:01Z",
        )
        store.commit(
            retire_delta,
            expected_head=first_head.snapshot_hash,
            client_request_id="request:family-retire",
            actor_id="actor:test",
        )

        retired_head = store.get_head("branch:main")
        replacement = {
            "schema": "policy.rule/1.0",
            "payload": {"effect": "allow"},
        }
        replacement_version = self.codec.document_hash(replacement)
        replacement_heads = dict(retired_heads)
        replacement_heads[logical_id] = replacement_version
        replacement_delta, _ = self.make_delta(
            delta_id="delta:family-rebind",
            branch_id="branch:main",
            parents=[retired_head],
            operations=[{
                "op_id": "op:family-rebind",
                "kind": "put-version",
                "logical_id": logical_id,
                "object_type": "policy-rule",
                "schema_ref": "policy.rule/1.0",
                "version_id": replacement_version,
                "value": replacement,
            }],
            result_heads=replacement_heads,
            created_at="2026-07-24T13:48:02Z",
        )
        with self.assertRaises(SchemaError):
            store.commit(
                replacement_delta,
                expected_head=retired_head.snapshot_hash,
                client_request_id="request:family-rebind",
                actor_id="actor:test",
            )
        self.assertEqual(retired_head, store.get_head("branch:main"))
        self.assertEqual(
            ("delta:family-first", "delta:family-retire"),
            store.history("branch:main"),
        )

    def test_replay_detects_delta_audit_tampering(self) -> None:
        store, main = self.commit_basic()
        key = ("default", "delta:demo-001")
        delta = self.codec.loads(store._deltas[key])
        delta["producer"]["run_id"] = "run:tampered"
        store._deltas[key] = self.codec.canonical_bytes(delta)
        with self.assertRaises(HashMismatchError):
            store.replay(snapshot_hash=main.snapshot_hash)

    def test_unsigned_fingerprint_and_authorization_outcome(self) -> None:
        verifier = self.new_store()[0].verifier
        delta = deepcopy(self.replay_case["delta"])
        original_fingerprint = verifier.fingerprint(delta)
        delta["signature"] = {
            "algorithm": "test-only",
            "value": "detached-signature-placeholder",
        }
        self.assertEqual(original_fingerprint, verifier.fingerprint(delta))

        store, initial = self.new_store()
        denied = deepcopy(self.replay_case["delta"])
        denied["delta_id"] = "delta:denied"
        denied["authorization"]["outcome"] = "deny"
        with self.assertRaises(AuthorizationError):
            store.commit(
                denied,
                expected_head=initial.snapshot_hash,
                client_request_id="request:denied",
                actor_id="actor:test",
            )
        self.assertEqual((), store.history("branch:main"))

    def test_source_digest_binding_is_tenant_wide(self) -> None:
        store = EvidenceStore(codec=self.codec)
        store.register_initial(
            self.replay_case["initial_snapshot"],
            objects=self.initial_objects,
            tenant_id="tenant:artifact-binding",
        )
        changed_source = deepcopy(self.initial_objects[0])
        changed_source["content_hash"] = "sha256:" + "b" * 64
        changed_source_version = self.codec.document_hash(changed_source)
        second_snapshot = deepcopy(self.replay_case["initial_snapshot"])
        second_snapshot["branch_id"] = "branch:other-genesis"
        second_snapshot["object_heads"]["artifact:demo-source"] = (
            changed_source_version
        )
        with self.assertRaises(SchemaError):
            store.register_initial(
                second_snapshot,
                objects=[changed_source, self.initial_objects[1]],
                tenant_id="tenant:artifact-binding",
            )
        self.assertEqual(
            ("branch:main",),
            store.list_branches(tenant_id="tenant:artifact-binding"),
        )

    def test_proof_metadata_is_bound_to_operations_and_known_sources(self) -> None:
        cases = []
        missing_verification = deepcopy(self.replay_case["delta"])
        missing_verification["delta_id"] = "delta:missing-verification-metadata"
        missing_verification["verification_result_ids"] = []
        cases.append((missing_verification, SchemaError))
        unknown_source = deepcopy(self.replay_case["delta"])
        unknown_source["delta_id"] = "delta:unknown-source-digest"
        unknown_source["source_artifact_digests"] = ["sha256:" + "c" * 64]
        cases.append((unknown_source, ReferenceError))

        for delta, error_type in cases:
            store, initial = self.new_store()
            with self.subTest(error=error_type.__name__):
                with self.assertRaises(error_type):
                    store.commit(
                        delta,
                        expected_head=initial.snapshot_hash,
                        client_request_id=f"request:{delta['delta_id']}",
                        actor_id="actor:test",
                    )
                self.assertEqual((), store.history("branch:main"))

if __name__ == "__main__":
    unittest.main()
