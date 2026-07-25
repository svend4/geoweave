"""Single-process, branch-aware in-memory reference EvidenceStore."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, replace
import hashlib
import hmac
import re
from threading import RLock
from typing import Any

from .codec import CanonicalCodec
from .errors import (
    DeltaIdReuseError,
    HashMismatchError,
    ReferenceError,
    SchemaError,
    StaleBaseError,
)
from .verifier import EvidenceDeltaVerifier, VerifiedApplication


BRANCH_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9._:-]*$")


@dataclass(frozen=True, slots=True)
class RevisionRecord:
    tenant_id: str
    project_id: str
    branch_id: str
    revision: int
    snapshot_hash: str
    parent_snapshot_hashes: tuple[str, ...]
    delta_id: str | None
    sequence_no: int


@dataclass(frozen=True, slots=True)
class CommitReceipt:
    tenant_id: str
    branch_id: str
    revision: int
    snapshot_hash: str
    delta_id: str
    delta_fingerprint: str
    client_request_id: str
    sequence_no: int
    idempotent: bool = False


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SchemaError(f"{name} must be a non-empty string")
    return value


class EvidenceStore:
    """Reference CAS/idempotency store.

    This class is thread-safe inside one Python process.  It is intentionally
    not a durable audit store, a process-safe database, or a security boundary.
    Returned values are decoded copies; mutable internal dictionaries are never
    exposed.
    """

    def __init__(
        self,
        *,
        codec: CanonicalCodec | None = None,
        verifier: EvidenceDeltaVerifier | None = None,
    ) -> None:
        self.codec = codec or CanonicalCodec()
        self.verifier = verifier or EvidenceDeltaVerifier(self.codec)
        self._lock = RLock()
        self._versions: dict[str, bytes] = {}
        self._snapshots: dict[str, bytes] = {}
        self._reachable_versions: dict[tuple[str, str], frozenset[str]] = {}
        self._revisions: dict[tuple[str, str], RevisionRecord] = {}
        self._branch_heads: dict[tuple[str, str], str] = {}
        self._branch_history: dict[tuple[str, str], list[str]] = {}
        self._tenant_versions: dict[str, set[str]] = {}
        self._artifact_content_hashes: dict[tuple[str, str], str] = {}
        self._logical_schema_families: dict[tuple[str, str], str] = {}
        self._deltas: dict[tuple[str, str], bytes] = {}
        self._delta_fingerprints: dict[tuple[str, str], str] = {}
        self._delta_storage_hashes: dict[tuple[str, str], str] = {}
        self._delta_receipts: dict[tuple[str, str], CommitReceipt] = {}
        self._request_receipts: dict[
            tuple[str, str, str], tuple[str, CommitReceipt]
        ] = {}
        self._sequence = 0

    def _decode(self, payload: bytes) -> dict[str, Any]:
        value = self.codec.loads(payload)
        if not isinstance(value, dict):
            raise SchemaError("stored contract value is not an object")
        return value

    def _decode_version(self, version_id: str) -> dict[str, Any]:
        payload = self._versions.get(version_id)
        if payload is None:
            raise ReferenceError(
                "object version does not exist",
                details={"version_id": version_id},
            )
        value = self._decode(payload)
        actual = self.codec.document_hash(value)
        if not hmac.compare_digest(actual, version_id):
            raise HashMismatchError(
                "stored object version bytes are corrupt",
                details={"expected": version_id, "actual": actual},
            )
        return value

    def _tenant_from_security(
        self,
        value: Mapping[str, Any],
        fallback: str,
    ) -> str:
        security = value.get("security")
        if isinstance(security, Mapping):
            declared = security.get("tenant_id")
            if declared is not None:
                declared = _text(declared, "security.tenant_id")
                if declared != fallback:
                    raise SchemaError(
                        "security tenant differs from operation tenant",
                        details={"declared": declared, "tenant": fallback},
                    )
        return fallback

    def _validate_branch_name(self, branch_id: str) -> None:
        if not BRANCH_PATTERN.fullmatch(branch_id):
            raise SchemaError(
                "branch_id contains unsupported characters",
                details={"branch_id": branch_id},
            )

    def register_initial(
        self,
        snapshot: Mapping[str, Any],
        *,
        objects: Sequence[Mapping[str, Any]],
        tenant_id: str = "default",
    ) -> RevisionRecord:
        if not isinstance(snapshot, Mapping):
            raise SchemaError("initial snapshot must be an object")
        snapshot = deepcopy(dict(snapshot))
        tenant_id = _text(tenant_id, "tenant_id")
        if snapshot.get("schema") != "evidence-snapshot/0.1":
            raise SchemaError("unsupported initial snapshot schema")
        project_id = _text(snapshot.get("project_id"), "snapshot.project_id")
        branch_id = _text(snapshot.get("branch_id"), "snapshot.branch_id")
        self._validate_branch_name(branch_id)
        revision = snapshot.get("revision")
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise SchemaError("snapshot.revision must be an integer")
        if revision != 0:
            raise SchemaError("registered genesis snapshot must have revision 0")
        self._tenant_from_security(snapshot, tenant_id)
        security = snapshot.get("security")
        if not isinstance(security, Mapping) or security.get(
            "classification"
        ) not in {"public", "internal", "confidential", "restricted"}:
            raise SchemaError("snapshot security classification is invalid")
        _text(snapshot.get("created_at"), "snapshot.created_at")

        raw_parents = snapshot.get("parent_snapshot_hashes")
        if not isinstance(raw_parents, Sequence) or isinstance(
            raw_parents, (str, bytes, bytearray)
        ):
            raise SchemaError("snapshot.parent_snapshot_hashes must be an array")
        parent_hashes = tuple(
            sorted(_text(item, "parent snapshot hash") for item in raw_parents)
        )
        if parent_hashes:
            raise SchemaError("registered genesis snapshot must not have parents")

        heads = snapshot.get("object_heads")
        if not isinstance(heads, Mapping):
            raise SchemaError("snapshot.object_heads must be an object")
        for logical_id, version_id in heads.items():
            _text(logical_id, "snapshot logical ID")
            _text(version_id, "snapshot version ID")

        raw_retired = snapshot.get("retired_logical_ids")
        if not isinstance(raw_retired, Sequence) or isinstance(
            raw_retired, (str, bytes, bytearray)
        ):
            raise SchemaError("snapshot.retired_logical_ids must be an array")
        retired = {
            _text(item, "retired logical ID") for item in raw_retired
        }
        overlap = retired.intersection(heads)
        if overlap:
            raise SchemaError(
                "active and retired logical IDs overlap",
                details={"logical_ids": sorted(overlap)},
            )

        prepared_versions: dict[str, bytes] = {}
        for raw_object in objects:
            if not isinstance(raw_object, Mapping):
                raise SchemaError("initial object must be an object")
            value = deepcopy(dict(raw_object))
            self._tenant_from_security(value, tenant_id)
            version_id = self.codec.document_hash(value)
            prepared_versions[version_id] = self.codec.canonical_bytes(value)

        snapshot_bytes = self.codec.canonical_bytes(snapshot)
        snapshot_hash = self.codec.document_hash(snapshot)
        extra_versions = set(prepared_versions) - set(heads.values())
        if extra_versions:
            raise SchemaError(
                "initial objects must be referenced by object_heads",
                details={"version_ids": sorted(extra_versions)},
            )
        reachable = frozenset(heads.values())
        key = (tenant_id, branch_id)
        with self._lock:
            if key in self._branch_heads:
                raise SchemaError("branch is already registered")
            owned_versions = self._tenant_versions.get(tenant_id, set())
            for logical_id, version_id in heads.items():
                if (
                    version_id not in prepared_versions
                    and version_id not in owned_versions
                ):
                    raise ReferenceError(
                        "initial snapshot references an unavailable object version",
                        details={
                            "logical_id": logical_id,
                            "version_id": version_id,
                        },
                    )
            for version_id, payload in prepared_versions.items():
                existing = self._versions.get(version_id)
                if existing is not None and existing != payload:
                    raise HashMismatchError(
                        "version digest is already bound to different bytes"
                    )
            state_versions = {
                version_id: (
                    self._decode(prepared_versions[version_id])
                    if version_id in prepared_versions
                    else self._decode_version(version_id)
                )
                for version_id in reachable
            }
            self.verifier.validate_materialized_state(
                heads=heads,
                versions=state_versions,
                inherited_classification=security["classification"],
            )
            logical_bindings: dict[str, str] = {}
            for logical_id, version_id in heads.items():
                schema = _text(
                    state_versions[version_id].get("schema"), "object.schema"
                )
                schema_family = schema.split("/", 1)[0]
                prior_family = self._logical_schema_families.get(
                    (tenant_id, logical_id)
                )
                if prior_family not in {None, schema_family}:
                    raise SchemaError(
                        "logical identity is already bound to another schema family",
                        details={"logical_id": logical_id},
                    )
                logical_bindings[logical_id] = schema_family
            artifact_bindings: dict[str, str] = {}
            for payload in prepared_versions.values():
                value = self._decode(payload)
                if value.get("schema") != "source-artifact/0.1":
                    continue
                artifact_id = _text(value.get("artifact_id"), "artifact_id")
                content_hash = _text(
                    value.get("content_hash"), "source-artifact.content_hash"
                )
                prior_in_batch = artifact_bindings.get(artifact_id)
                prior_in_tenant = self._artifact_content_hashes.get(
                    (tenant_id, artifact_id)
                )
                if (
                    prior_in_batch not in {None, content_hash}
                    or prior_in_tenant not in {None, content_hash}
                ):
                    raise SchemaError(
                        "SourceArtifact content_hash is already bound in tenant",
                        details={"artifact_id": artifact_id},
                    )
                artifact_bindings[artifact_id] = content_hash
            existing_snapshot = self._snapshots.get(snapshot_hash)
            if (
                existing_snapshot is not None
                and existing_snapshot != snapshot_bytes
            ):
                raise HashMismatchError(
                    "snapshot digest is bound to different canonical bytes"
                )

            next_sequence = self._sequence + 1
            record = RevisionRecord(
                tenant_id=tenant_id,
                project_id=project_id,
                branch_id=branch_id,
                revision=revision,
                snapshot_hash=snapshot_hash,
                parent_snapshot_hashes=parent_hashes,
                delta_id=None,
                sequence_no=next_sequence,
            )

            # All fallible validation is complete before these mutations.
            self._versions.update(prepared_versions)
            self._tenant_versions.setdefault(tenant_id, set()).update(
                prepared_versions
            )
            for artifact_id, content_hash in artifact_bindings.items():
                self._artifact_content_hashes[(tenant_id, artifact_id)] = (
                    content_hash
                )
            for logical_id, schema_family in logical_bindings.items():
                self._logical_schema_families[(tenant_id, logical_id)] = (
                    schema_family
                )
            self._snapshots[snapshot_hash] = snapshot_bytes
            self._reachable_versions[(tenant_id, snapshot_hash)] = reachable
            self._sequence = next_sequence
            self._revisions[(tenant_id, snapshot_hash)] = record
            self._branch_heads[key] = snapshot_hash
            self._branch_history[key] = []
            return record
    def create_branch(
        self,
        branch_id: str,
        *,
        from_branch: str,
        expected_source_head: str,
        created_at: str,
        tenant_id: str = "default",
    ) -> RevisionRecord:
        branch_id = _text(branch_id, "branch_id")
        from_branch = _text(from_branch, "from_branch")
        created_at = _text(created_at, "created_at")
        tenant_id = _text(tenant_id, "tenant_id")
        self._validate_branch_name(branch_id)
        source_key = (tenant_id, from_branch)
        target_key = (tenant_id, branch_id)
        with self._lock:
            if target_key in self._branch_heads:
                raise SchemaError("target branch already exists")
            source_head = self._branch_heads.get(source_key)
            if source_head is None:
                raise ReferenceError("source branch does not exist")
            if not hmac.compare_digest(source_head, expected_source_head):
                raise StaleBaseError(
                    "source branch head changed",
                    details={
                        "expected": expected_source_head,
                        "actual": source_head,
                    },
                )
            source = self._decode(self._snapshots[source_head])
            fork = {
                "schema": "evidence-snapshot/0.1",
                "project_id": source["project_id"],
                "branch_id": branch_id,
                "revision": source["revision"],
                "parent_snapshot_hashes": [source_head],
                "object_heads": deepcopy(source["object_heads"]),
                "retired_logical_ids": list(source["retired_logical_ids"]),
                "created_at": created_at,
                "security": deepcopy(source["security"]),
            }
            snapshot_hash = self.codec.document_hash(fork)
            self._snapshots[snapshot_hash] = self.codec.canonical_bytes(fork)
            self._reachable_versions[(
                tenant_id,
                snapshot_hash,
            )] = self._reachable_versions[(tenant_id, source_head)]
            self._sequence += 1
            record = RevisionRecord(
                tenant_id=tenant_id,
                project_id=source["project_id"],
                branch_id=branch_id,
                revision=source["revision"],
                snapshot_hash=snapshot_hash,
                parent_snapshot_hashes=(source_head,),
                delta_id=None,
                sequence_no=self._sequence,
            )
            self._revisions[(tenant_id, snapshot_hash)] = record
            self._branch_heads[target_key] = snapshot_hash
            self._branch_history[target_key] = []
            return record

    def _request_fingerprint(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        client_request_id: str,
        branch_id: str,
        expected_head: str,
        delta_fingerprint: str,
    ) -> str:
        return self.codec.document_hash(
            {
                "tenant_id": tenant_id,
                "actor_id": actor_id,
                "client_request_id": client_request_id,
                "branch_id": branch_id,
                "expected_head": expected_head,
                "delta_fingerprint": delta_fingerprint,
            },
            schema_name="commit-request",
        )

    def _idempotent_receipt(
        self,
        *,
        request_key: tuple[str, str, str],
        request_fingerprint: str,
        delta_id: str,
        delta_fingerprint: str,
    ) -> CommitReceipt | None:
        request_entry = self._request_receipts.get(request_key)
        if request_entry is not None:
            stored_fingerprint, receipt = request_entry
            if not hmac.compare_digest(
                stored_fingerprint, request_fingerprint
            ):
                raise DeltaIdReuseError(
                    "client_request_id was reused with different content/context",
                    details={"client_request_id": request_key[2]},
                )
            return replace(receipt, idempotent=True)

        delta_key = (request_key[0], delta_id)
        stored_delta_fingerprint = self._delta_fingerprints.get(delta_key)
        if stored_delta_fingerprint is not None:
            if not hmac.compare_digest(
                stored_delta_fingerprint, delta_fingerprint
            ):
                raise DeltaIdReuseError(
                    "delta_id was reused with different unsigned content",
                    details={"delta_id": delta_id},
                )
            original = self._delta_receipts[delta_key]
            receipt = replace(
                original,
                client_request_id=request_key[2],
            )
            self._request_receipts[request_key] = (
                request_fingerprint,
                receipt,
            )
            return replace(receipt, idempotent=True)
        return None

    def _resolve_parent_snapshots_locked(
        self,
        delta: Mapping[str, Any],
        *,
        tenant_id: str,
    ) -> tuple[
        list[dict[str, Any]],
        tuple[str, ...],
        dict[str, dict[str, Any]],
        tuple[dict[str, dict[str, Any]], ...],
    ]:
        parents = delta.get("parents")
        if not isinstance(parents, Sequence) or isinstance(
            parents, (str, bytes, bytearray)
        ):
            raise SchemaError("delta.parents must be an array")
        snapshots: list[dict[str, Any]] = []
        parent_hashes: list[str] = []
        reachable: set[str] = set()
        parent_version_contexts: list[dict[str, dict[str, Any]]] = []
        for raw_parent in parents:
            if not isinstance(raw_parent, Mapping):
                raise SchemaError("delta parent must be an object")
            parent_branch = _text(
                raw_parent.get("branch_id"), "parent.branch_id"
            )
            declared_hash = _text(
                raw_parent.get("snapshot_hash"), "parent.snapshot_hash"
            )
            actual_head = self._branch_heads.get((tenant_id, parent_branch))
            if actual_head is None:
                raise ReferenceError(
                    "parent branch does not exist",
                    details={"branch_id": parent_branch},
                )
            if not hmac.compare_digest(actual_head, declared_hash):
                raise StaleBaseError(
                    "parent branch head changed",
                    details={
                        "branch_id": parent_branch,
                        "expected": declared_hash,
                        "actual": actual_head,
                    },
                )
            snapshots.append(self._decode(self._snapshots[actual_head]))
            parent_hashes.append(actual_head)
            parent_reachable = self._reachable_versions[
                (tenant_id, actual_head)
            ]
            parent_context = {
                version_id: self._decode_version(version_id)
                for version_id in parent_reachable
            }
            parent_version_contexts.append(parent_context)
            reachable.update(parent_reachable)
        known_versions = {
            version_id: self._decode_version(version_id)
            for version_id in reachable
        }
        return (
            snapshots,
            tuple(parent_hashes),
            known_versions,
            tuple(parent_version_contexts),
        )

    def commit(
        self,
        delta: Mapping[str, Any] | str | bytes | bytearray,
        *,
        expected_head: str,
        client_request_id: str,
        actor_id: str,
        tenant_id: str = "default",
    ) -> CommitReceipt:
        """CAS-commit one delta, with retry-safe request idempotency."""

        if isinstance(delta, Mapping):
            parsed = deepcopy(dict(delta))
            self.codec.canonical_bytes(parsed)
        else:
            parsed = self.codec.loads(delta)
            if not isinstance(parsed, dict):
                raise SchemaError("EvidenceDelta must be an object")
        self.verifier.validate_envelope(parsed)

        expected_head = _text(expected_head, "expected_head")
        client_request_id = _text(client_request_id, "client_request_id")
        actor_id = _text(actor_id, "actor_id")
        tenant_id = _text(tenant_id, "tenant_id")
        self._tenant_from_security(parsed, tenant_id)
        for raw_operation in parsed["operations"]:
            operation = raw_operation if isinstance(raw_operation, Mapping) else {}
            for value_field in ("value", "relation", "verification", "decision"):
                operation_value = operation.get(value_field)
                if isinstance(operation_value, Mapping):
                    self._tenant_from_security(operation_value, tenant_id)
        branch_id = _text(parsed["branch_id"], "delta.branch_id")
        self._validate_branch_name(branch_id)
        delta_id = _text(parsed["delta_id"], "delta.delta_id")
        delta_fingerprint = self.verifier.fingerprint(parsed)
        request_key = (tenant_id, actor_id, client_request_id)
        request_fingerprint = self._request_fingerprint(
            tenant_id=tenant_id,
            actor_id=actor_id,
            client_request_id=client_request_id,
            branch_id=branch_id,
            expected_head=expected_head,
            delta_fingerprint=delta_fingerprint,
        )

        with self._lock:
            receipt = self._idempotent_receipt(
                request_key=request_key,
                request_fingerprint=request_fingerprint,
                delta_id=delta_id,
                delta_fingerprint=delta_fingerprint,
            )
            if receipt is not None:
                return receipt
            current_head = self._branch_heads.get((tenant_id, branch_id))
            if current_head is None:
                raise ReferenceError("target branch does not exist")
            if not hmac.compare_digest(current_head, expected_head):
                raise StaleBaseError(
                    "target branch head changed",
                    details={
                        "expected": expected_head,
                        "actual": current_head,
                    },
                )
            target_parent_is_pinned = any(
                isinstance(parent, Mapping)
                and parent.get("branch_id") == branch_id
                and parent.get("snapshot_hash") == current_head
                for parent in parsed["parents"]
            )
            if not target_parent_is_pinned:
                raise StaleBaseError(
                    "delta parents do not include the target branch head",
                    details={
                        "branch_id": branch_id,
                        "snapshot_hash": current_head,
                    },
                )
            (
                parent_snapshots,
                parent_heads,
                known_versions,
                parent_version_contexts,
            ) = self._resolve_parent_snapshots_locked(
                parsed,
                tenant_id=tenant_id,
            )

        # Expensive canonical/semantic verification deliberately happens
        # outside the store lock.
        plan = self.verifier.verify(
            parsed,
            parent_snapshots=parent_snapshots,
            known_versions=known_versions,
            parent_known_versions=parent_version_contexts,
        )

        with self._lock:
            receipt = self._idempotent_receipt(
                request_key=request_key,
                request_fingerprint=request_fingerprint,
                delta_id=delta_id,
                delta_fingerprint=delta_fingerprint,
            )
            if receipt is not None:
                return receipt
            current_head = self._branch_heads.get((tenant_id, branch_id))
            if current_head is None or not hmac.compare_digest(
                current_head, expected_head
            ):
                raise StaleBaseError("target branch changed during verification")
            (
                _,
                current_parent_heads,
                _,
                _,
            ) = self._resolve_parent_snapshots_locked(
                parsed,
                tenant_id=tenant_id,
            )
            if tuple(sorted(current_parent_heads)) != tuple(
                sorted(parent_heads)
            ):
                raise StaleBaseError("a parent branch changed during verification")
            if tuple(sorted(parent_heads)) != plan.parent_hashes:
                raise StaleBaseError("verified plan is bound to other parents")

            planned_snapshot = self._decode(plan.snapshot_bytes)
            planned_version_bytes = dict(plan.new_versions)
            logical_bindings: dict[str, str] = {}
            for logical_id, version_id in planned_snapshot["object_heads"].items():
                value = (
                    self._decode(planned_version_bytes[version_id])
                    if version_id in planned_version_bytes
                    else self._decode_version(version_id)
                )
                schema_family = _text(
                    value.get("schema"), "object.schema"
                ).split("/", 1)[0]
                prior_family = self._logical_schema_families.get(
                    (tenant_id, logical_id)
                )
                if prior_family not in {None, schema_family}:
                    raise SchemaError(
                        "logical identity is already bound to another schema family",
                        details={"logical_id": logical_id},
                    )
                logical_bindings[logical_id] = schema_family

            artifact_bindings: dict[str, str] = {}
            for version_id, payload in plan.new_versions:
                existing = self._versions.get(version_id)
                if existing is not None and existing != payload:
                    raise HashMismatchError(
                        "version digest is bound to different canonical bytes"
                    )
                value = self._decode(payload)
                if value.get("schema") != "source-artifact/0.1":
                    continue
                artifact_id = _text(value.get("artifact_id"), "artifact_id")
                content_hash = _text(
                    value.get("content_hash"), "source-artifact.content_hash"
                )
                prior_in_batch = artifact_bindings.get(artifact_id)
                prior_in_tenant = self._artifact_content_hashes.get(
                    (tenant_id, artifact_id)
                )
                if (
                    prior_in_batch not in {None, content_hash}
                    or prior_in_tenant not in {None, content_hash}
                ):
                    raise SchemaError(
                        "SourceArtifact content_hash is already bound in tenant",
                        details={"artifact_id": artifact_id},
                    )
                artifact_bindings[artifact_id] = content_hash

            # No operation below this point can fail under normal in-memory
            # conditions; the state transition is committed as one locked unit.
            for version_id, payload in plan.new_versions:
                self._versions[version_id] = payload
            self._tenant_versions.setdefault(tenant_id, set()).update(
                version_id for version_id, _ in plan.new_versions
            )
            for artifact_id, content_hash in artifact_bindings.items():
                self._artifact_content_hashes[(tenant_id, artifact_id)] = (
                    content_hash
                )
            for logical_id, schema_family in logical_bindings.items():
                self._logical_schema_families[(tenant_id, logical_id)] = (
                    schema_family
                )
            self._snapshots[plan.snapshot_hash] = plan.snapshot_bytes
            reachable: set[str] = set()
            for parent_hash in plan.parent_hashes:
                reachable.update(self._reachable_versions[(tenant_id, parent_hash)])
            reachable.update(version_id for version_id, _ in plan.new_versions)
            self._reachable_versions[(tenant_id, plan.snapshot_hash)] = frozenset(reachable)
            self._deltas[(tenant_id, delta_id)] = plan.delta_bytes
            self._delta_fingerprints[(tenant_id, delta_id)] = plan.fingerprint
            self._delta_storage_hashes[(tenant_id, delta_id)] = (
                self.codec.raw_hash(plan.delta_bytes)
            )
            self._branch_heads[(tenant_id, branch_id)] = plan.snapshot_hash
            self._branch_history[(tenant_id, branch_id)].append(delta_id)
            snapshot = planned_snapshot
            self._sequence += 1
            record = RevisionRecord(
                tenant_id=tenant_id,
                project_id=snapshot["project_id"],
                branch_id=branch_id,
                revision=snapshot["revision"],
                snapshot_hash=plan.snapshot_hash,
                parent_snapshot_hashes=plan.parent_hashes,
                delta_id=delta_id,
                sequence_no=self._sequence,
            )
            self._revisions[(tenant_id, plan.snapshot_hash)] = record
            receipt = CommitReceipt(
                tenant_id=tenant_id,
                branch_id=branch_id,
                revision=snapshot["revision"],
                snapshot_hash=plan.snapshot_hash,
                delta_id=delta_id,
                delta_fingerprint=plan.fingerprint,
                client_request_id=client_request_id,
                sequence_no=self._sequence,
            )
            self._delta_receipts[(tenant_id, delta_id)] = receipt
            self._request_receipts[request_key] = (
                request_fingerprint,
                receipt,
            )
            return receipt

    def get_head(
        self,
        branch_id: str,
        *,
        tenant_id: str = "default",
    ) -> RevisionRecord:
        with self._lock:
            snapshot_hash = self._branch_heads.get((tenant_id, branch_id))
            if snapshot_hash is None:
                raise ReferenceError("branch does not exist")
            return self._revisions[(tenant_id, snapshot_hash)]

    def get_snapshot(
        self,
        *,
        branch_id: str | None = None,
        snapshot_hash: str | None = None,
        tenant_id: str = "default",
    ) -> dict[str, Any]:
        if (branch_id is None) == (snapshot_hash is None):
            raise ValueError("provide exactly one of branch_id or snapshot_hash")
        with self._lock:
            if branch_id is not None:
                snapshot_hash = self._branch_heads.get((tenant_id, branch_id))
                if snapshot_hash is None:
                    raise ReferenceError("branch does not exist")
            assert snapshot_hash is not None
            payload = self._snapshots.get(snapshot_hash)
            record = self._revisions.get((tenant_id, snapshot_hash))
            if payload is None or record is None:
                raise ReferenceError("snapshot does not exist")
            return self._decode(payload)

    def get_version(
        self,
        version_id: str,
        *,
        tenant_id: str = "default",
    ) -> dict[str, Any]:
        with self._lock:
            if version_id not in self._tenant_versions.get(tenant_id, set()):
                raise ReferenceError("object version does not exist")
            return self._decode_version(version_id)

    def history(
        self,
        branch_id: str,
        *,
        tenant_id: str = "default",
    ) -> tuple[str, ...]:
        with self._lock:
            try:
                return tuple(self._branch_history[(tenant_id, branch_id)])
            except KeyError as exc:
                raise ReferenceError("branch does not exist") from exc

    def list_branches(self, *, tenant_id: str = "default") -> tuple[str, ...]:
        with self._lock:
            return tuple(
                sorted(
                    branch
                    for tenant, branch in self._branch_heads
                    if tenant == tenant_id
                )
            )

    def replay(
        self,
        *,
        snapshot_hash: str,
        tenant_id: str = "default",
    ) -> dict[str, Any]:
        """Re-verify snapshots, object versions, and deltas through a DAG head."""

        memo: dict[str, dict[str, Any]] = {}

        def reachable_ids(current_hash: str) -> frozenset[str]:
            value = self._reachable_versions.get((tenant_id, current_hash))
            if value is None:
                raise ReferenceError("snapshot reachability record is missing")
            return value

        def decode_versions(version_ids: Sequence[str]) -> dict[str, dict[str, Any]]:
            return {
                version_id: self._decode_version(version_id)
                for version_id in version_ids
            }

        def replay_one(current_hash: str) -> dict[str, Any]:
            if current_hash in memo:
                return deepcopy(memo[current_hash])
            record = self._revisions.get((tenant_id, current_hash))
            payload = self._snapshots.get(current_hash)
            if record is None or payload is None:
                raise ReferenceError("snapshot does not exist")
            stored = self._decode(payload)
            actual_hash = self.codec.document_hash(stored)
            if not hmac.compare_digest(actual_hash, current_hash):
                raise HashMismatchError("stored snapshot bytes are corrupt")
            if (
                stored.get("project_id") != record.project_id
                or stored.get("branch_id") != record.branch_id
                or stored.get("revision") != record.revision
                or tuple(sorted(stored.get("parent_snapshot_hashes", ())))
                != tuple(sorted(record.parent_snapshot_hashes))
            ):
                raise HashMismatchError(
                    "revision metadata differs from the stored snapshot"
                )

            if record.delta_id is None and not record.parent_snapshot_hashes:
                root_reachable = reachable_ids(current_hash)
                if set(root_reachable) != set(stored["object_heads"].values()):
                    raise HashMismatchError(
                        "genesis reachability differs from object heads"
                    )
                versions = decode_versions(root_reachable)
                security = stored.get("security")
                if not isinstance(security, Mapping):
                    raise SchemaError("snapshot.security must be an object")
                self.verifier.validate_materialized_state(
                    heads=stored["object_heads"],
                    versions=versions,
                    inherited_classification=security.get("classification"),
                )
                memo[current_hash] = stored
                return deepcopy(stored)

            if record.delta_id is None:
                if len(record.parent_snapshot_hashes) != 1:
                    raise HashMismatchError(
                        "fork revision must have exactly one parent"
                    )
                parent_hash = record.parent_snapshot_hashes[0]
                parent = replay_one(parent_hash)
                expected_fork = {
                    "schema": "evidence-snapshot/0.1",
                    "project_id": parent["project_id"],
                    "branch_id": record.branch_id,
                    "revision": parent["revision"],
                    "parent_snapshot_hashes": [parent_hash],
                    "object_heads": deepcopy(parent["object_heads"]),
                    "retired_logical_ids": list(parent["retired_logical_ids"]),
                    "created_at": stored["created_at"],
                    "security": deepcopy(parent["security"]),
                }
                expected_hash = self.codec.document_hash(expected_fork)
                if not hmac.compare_digest(expected_hash, current_hash):
                    raise HashMismatchError(
                        "fork snapshot differs from its source revision"
                    )
                if reachable_ids(current_hash) != reachable_ids(parent_hash):
                    raise HashMismatchError(
                        "fork reachability differs from its source revision"
                    )
                memo[current_hash] = expected_fork
                return deepcopy(expected_fork)

            parent_snapshots = [
                replay_one(parent_hash)
                for parent_hash in record.parent_snapshot_hashes
            ]
            reachable: set[str] = set()
            parent_version_contexts: list[dict[str, dict[str, Any]]] = []
            for parent_hash in record.parent_snapshot_hashes:
                parent_reachable = reachable_ids(parent_hash)
                parent_version_contexts.append(
                    decode_versions(parent_reachable)
                )
                reachable.update(parent_reachable)
            known_versions = decode_versions(sorted(reachable))

            delta_key = (tenant_id, record.delta_id)
            delta_payload = self._deltas.get(delta_key)
            stored_fingerprint = self._delta_fingerprints.get(delta_key)
            stored_bytes_hash = self._delta_storage_hashes.get(delta_key)
            if (
                delta_payload is None
                or stored_fingerprint is None
                or stored_bytes_hash is None
            ):
                raise ReferenceError("delta audit record is incomplete")
            if not hmac.compare_digest(
                self.codec.raw_hash(delta_payload), stored_bytes_hash
            ):
                raise HashMismatchError("stored delta bytes are corrupt")
            delta = self._decode(delta_payload)
            if delta.get("delta_id") != record.delta_id:
                raise HashMismatchError("revision points to another delta ID")
            plan = self.verifier.verify(
                delta,
                parent_snapshots=parent_snapshots,
                known_versions=known_versions,
                parent_known_versions=parent_version_contexts,
            )
            if not hmac.compare_digest(plan.fingerprint, stored_fingerprint):
                raise HashMismatchError("stored delta fingerprint differs")
            if not hmac.compare_digest(plan.snapshot_hash, current_hash):
                raise HashMismatchError("replayed revision hash differs")
            expected_reachable = set(reachable)
            expected_reachable.update(
                version_id for version_id, _ in plan.new_versions
            )
            if expected_reachable != set(reachable_ids(current_hash)):
                raise HashMismatchError("snapshot reachability record differs")
            memo[current_hash] = self._decode(plan.snapshot_bytes)
            return deepcopy(memo[current_hash])

        with self._lock:
            return replay_one(snapshot_hash)

__all__ = [
    "CommitReceipt",
    "EvidenceStore",
    "RevisionRecord",
]
