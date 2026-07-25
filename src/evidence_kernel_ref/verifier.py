"""Pure semantic verification and materialization of EvidenceDelta documents."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import hmac
from typing import Any

from .codec import CanonicalCodec
from .errors import (
    AuthorizationError,
    CalibrationError,
    HashMismatchError,
    MergeConflictError,
    ReferenceError,
    ReplayResultError,
    SchemaError,
    SecurityDowngradeError,
    StaleBaseError,
)


JSONMapping = Mapping[str, Any]

SUPPORTED_OPERATIONS = {
    "put-version",
    "retire",
    "relate",
    "unrelate",
    "record-verification",
    "record-decision",
    "merge-branch",
}

SECURITY_RANK = {
    "public": 0,
    "internal": 1,
    "confidential": 2,
    "restricted": 3,
}

IDENTITY_FIELDS = {
    "source-artifact": "artifact_id",
    "observation": "observation_id",
    "claim": "claim_id",
    "evidence-link": "link_id",
    "confidence-statement": "confidence_id",
    "verification-result": "verification_id",
    "hypothesis-branch": "hypothesis_id",
    "decision-record": "decision_id",
}

OBJECT_KIND_SCHEMAS = {
    "source-artifact": "source-artifact",
    "observation": "observation",
    "claim": "claim",
    "evidence-link": "evidence-link",
    "hypothesis": "hypothesis-branch",
    "verification": "verification-result",
    "confidence": "confidence-statement",
    "decision": "decision-record",
}


@dataclass(frozen=True, slots=True)
class VerifiedApplication:
    """Immutable verifier output safe to commit after a final CAS check."""

    delta_id: str
    branch_id: str
    fingerprint: str
    delta_bytes: bytes
    snapshot_bytes: bytes
    snapshot_hash: str
    parent_hashes: tuple[str, ...]
    new_versions: tuple[tuple[str, bytes], ...]
    touched_logical_ids: tuple[str, ...]


def _mapping(value: Any, name: str) -> JSONMapping:
    if not isinstance(value, Mapping):
        raise SchemaError(f"{name} must be an object")
    return value


def _array(value: Any, name: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(
        value, (str, bytes, bytearray)
    ):
        raise SchemaError(f"{name} must be an array")
    return value


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SchemaError(f"{name} must be a non-empty string")
    return value


def _integer(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SchemaError(f"{name} must be an integer")
    return value


def _classification(value: JSONMapping, name: str) -> str:
    security = _mapping(value.get("security"), f"{name}.security")
    classification = _text(
        security.get("classification"),
        f"{name}.security.classification",
    )
    if classification not in SECURITY_RANK:
        raise SchemaError(f"unsupported security classification: {classification}")
    return classification


class EvidenceDeltaVerifier:
    """Validate and materialize a delta without mutating caller-owned state."""

    required_delta_fields = {
        "schema",
        "delta_id",
        "project_id",
        "branch_id",
        "parents",
        "new_revision",
        "operations",
        "affected_claim_ids",
        "source_artifact_digests",
        "producer",
        "verification_result_ids",
        "created_at",
        "result_snapshot_hash",
        "security",
        "signature",
    }

    def __init__(self, codec: CanonicalCodec | None = None) -> None:
        self.codec = codec or CanonicalCodec()

    def unsigned_delta(self, delta: JSONMapping) -> dict[str, Any]:
        unsigned = deepcopy(dict(delta))
        unsigned.pop("signature", None)
        return unsigned

    def fingerprint(self, delta: JSONMapping) -> str:
        return self.codec.document_hash(
            self.unsigned_delta(delta),
            schema_name="evidence-delta",
        )

    def validate_envelope(self, delta: JSONMapping) -> None:
        missing = sorted(self.required_delta_fields - set(delta))
        if missing:
            raise SchemaError(
                "EvidenceDelta is missing required fields",
                details={"missing": missing},
            )
        if delta.get("schema") != "evidence-delta/0.1":
            raise SchemaError("unsupported EvidenceDelta schema")
        _text(delta.get("delta_id"), "delta_id")
        _text(delta.get("project_id"), "project_id")
        _text(delta.get("branch_id"), "branch_id")
        new_revision = _integer(delta.get("new_revision"), "new_revision")
        if new_revision <= 0:
            raise SchemaError("new_revision must be positive")
        parents = _array(delta.get("parents"), "parents")
        operations = _array(delta.get("operations"), "operations")
        if not parents:
            raise SchemaError("parents must not be empty")
        if not operations:
            raise SchemaError("operations must not be empty")
        seen_parent_branches: set[str] = set()
        for index, raw_parent in enumerate(parents):
            parent = _mapping(raw_parent, f"parents[{index}]")
            branch_id = _text(
                parent.get("branch_id"), f"parents[{index}].branch_id"
            )
            if branch_id in seen_parent_branches:
                raise SchemaError("parent branch IDs must be unique")
            seen_parent_branches.add(branch_id)
            revision = _integer(
                parent.get("revision"), f"parents[{index}].revision"
            )
            if revision < 0:
                raise SchemaError("parent revision must be non-negative")
            _text(
                parent.get("snapshot_hash"),
                f"parents[{index}].snapshot_hash",
            )
        operation_ids: set[str] = set()
        for index, raw_operation in enumerate(operations):
            operation = _mapping(raw_operation, f"operations[{index}]")
            op_id = _text(operation.get("op_id"), f"operations[{index}].op_id")
            if op_id in operation_ids:
                raise SchemaError("operation IDs must be unique")
            operation_ids.add(op_id)
            kind = _text(operation.get("kind"), f"operations[{index}].kind")
            if kind not in SUPPORTED_OPERATIONS:
                raise SchemaError(
                    f"unsupported operation: {kind}",
                    details={"operation": kind},
                )
        _classification(delta, "delta")
        authorization = delta.get("authorization")
        if authorization is not None:
            authorization = _mapping(authorization, "authorization")
            outcome = _text(
                authorization.get("outcome"), "authorization.outcome"
            )
            if outcome != "allow":
                raise AuthorizationError(
                    "delta authorization outcome is not allow",
                    details={"outcome": outcome},
                )
        self.codec.canonical_bytes(delta)

    def _verify_parents(
        self,
        delta: JSONMapping,
        parent_snapshots: Sequence[JSONMapping],
    ) -> tuple[str, ...]:
        declared = _array(delta["parents"], "parents")
        if len(declared) != len(parent_snapshots):
            raise StaleBaseError(
                "resolved parent count differs from delta",
                details={
                    "declared": len(declared),
                    "resolved": len(parent_snapshots),
                },
            )
        resolved_by_branch: dict[str, JSONMapping] = {}
        for raw_snapshot in parent_snapshots:
            snapshot = _mapping(raw_snapshot, "parent snapshot")
            branch_id = _text(snapshot.get("branch_id"), "snapshot.branch_id")
            if branch_id in resolved_by_branch:
                raise StaleBaseError("resolved parent branches are not unique")
            resolved_by_branch[branch_id] = snapshot

        hashes: list[str] = []
        revisions: list[int] = []
        project_id = _text(delta["project_id"], "project_id")
        for raw_parent in declared:
            parent = _mapping(raw_parent, "parent")
            branch_id = _text(parent["branch_id"], "parent.branch_id")
            snapshot = resolved_by_branch.get(branch_id)
            if snapshot is None:
                raise StaleBaseError(
                    "declared parent branch was not resolved",
                    details={"branch_id": branch_id},
                )
            if snapshot.get("project_id") != project_id:
                raise StaleBaseError("parent belongs to another project")
            revision = _integer(snapshot.get("revision"), "snapshot.revision")
            expected_revision = _integer(parent["revision"], "parent.revision")
            actual_hash = self.codec.document_hash(snapshot)
            expected_hash = _text(parent["snapshot_hash"], "parent.snapshot_hash")
            if revision != expected_revision or not hmac.compare_digest(
                actual_hash, expected_hash
            ):
                raise StaleBaseError(
                    "parent revision or hash is stale",
                    details={
                        "branch_id": branch_id,
                        "expected_revision": expected_revision,
                        "actual_revision": revision,
                        "expected_hash": expected_hash,
                        "actual_hash": actual_hash,
                    },
                )
            hashes.append(actual_hash)
            revisions.append(revision)

        expected_new_revision = max(revisions) + 1
        if delta["new_revision"] != expected_new_revision:
            raise StaleBaseError(
                "new_revision must follow the newest parent",
                details={
                    "expected": expected_new_revision,
                    "actual": delta["new_revision"],
                },
            )
        return tuple(hashes)

    def _merge_parent_state(
        self,
        delta: JSONMapping,
        parent_snapshots: Sequence[JSONMapping],
    ) -> tuple[dict[str, str], set[str], set[str]]:
        heads: dict[str, str] = {}
        retired: set[str] = set()
        conflicts: set[str] = set()

        for snapshot in parent_snapshots:
            snapshot_heads = _mapping(snapshot.get("object_heads"), "object_heads")
            snapshot_retired = set(
                _text(item, "retired logical ID")
                for item in _array(
                    snapshot.get("retired_logical_ids", []),
                    "retired_logical_ids",
                )
            )
            for logical_id, version_id in snapshot_heads.items():
                logical_id = _text(logical_id, "logical ID")
                version_id = _text(version_id, "version ID")
                if logical_id in retired:
                    conflicts.add(logical_id)
                    continue
                current = heads.get(logical_id)
                if current is not None and current != version_id:
                    conflicts.add(logical_id)
                else:
                    heads[logical_id] = version_id
            for logical_id in snapshot_retired:
                if logical_id in heads:
                    conflicts.add(logical_id)
                retired.add(logical_id)

        merge_operations = [
            _mapping(operation, "merge operation")
            for operation in _array(delta["operations"], "operations")
            if _mapping(operation, "operation").get("kind") == "merge-branch"
        ]
        if len(parent_snapshots) > 1:
            if len(merge_operations) != 1:
                raise SchemaError(
                    "a multi-parent delta requires exactly one merge-branch operation"
                )
            merge_operation = merge_operations[0]
            if _text(
                merge_operation.get("branch_id"), "merge-branch.branch_id"
            ) != _text(delta.get("branch_id"), "delta.branch_id"):
                raise SchemaError("merge operation targets another branch")
            expected_parent_heads = sorted(
                (
                    _text(parent.get("branch_id"), "parent.branch_id"),
                    _integer(parent.get("revision"), "parent.revision"),
                    _text(parent.get("snapshot_hash"), "parent.snapshot_hash"),
                )
                for raw_parent in _array(delta["parents"], "parents")
                for parent in (_mapping(raw_parent, "parent"),)
            )
            actual_parent_heads = sorted(
                (
                    _text(parent.get("branch_id"), "merge parent.branch_id"),
                    _integer(parent.get("revision"), "merge parent.revision"),
                    _text(
                        parent.get("snapshot_hash"),
                        "merge parent.snapshot_hash",
                    ),
                )
                for raw_parent in _array(
                    merge_operation.get("parent_heads"),
                    "merge-branch.parent_heads",
                )
                for parent in (_mapping(raw_parent, "merge parent"),)
            )
            if actual_parent_heads != expected_parent_heads:
                raise SchemaError(
                    "merge operation parent_heads differ from delta parents"
                )
            declared_conflicts = set(
                _text(item, "conflict ID")
                for item in _array(
                    merge_operation.get("conflict_ids", []),
                    "conflict_ids",
                )
            )
            if not conflicts.issubset(declared_conflicts):
                raise MergeConflictError(
                    "merge operation does not declare every conflict",
                    details={"conflicts": sorted(conflicts)},
                )
            resolution_targets = {
                _text(operation.get("logical_id"), "operation.logical_id")
                for raw_operation in _array(delta["operations"], "operations")
                if (operation := _mapping(raw_operation, "operation")).get("kind")
                in {
                    "put-version",
                    "relate",
                    "record-verification",
                    "record-decision",
                }
            }
            unresolved = conflicts - resolution_targets
            if unresolved:
                raise MergeConflictError(
                    "merge has unresolved logical-ID conflicts",
                    details={"conflicts": sorted(unresolved)},
                )
        elif merge_operations:
            raise SchemaError("merge-branch requires more than one parent")

        for logical_id in conflicts:
            heads.pop(logical_id, None)
            retired.discard(logical_id)
        return heads, retired, conflicts

    def _install_value(
        self,
        *,
        logical_id: str,
        version_id: str,
        value: JSONMapping,
        heads: dict[str, str],
        retired: set[str],
        versions: dict[str, JSONMapping],
        new_versions: dict[str, JSONMapping],
        schema_ref: str | None = None,
    ) -> None:
        if schema_ref is not None and value.get("schema") != schema_ref:
            raise SchemaError(
                "operation schema_ref differs from value.schema",
                details={
                    "schema_ref": schema_ref,
                    "value_schema": value.get("schema"),
                },
            )
        schema = _text(value.get("schema"), "value.schema")
        schema_name = schema.split("/", 1)[0]
        identity_field = IDENTITY_FIELDS.get(schema_name)
        if identity_field is not None:
            embedded_id = _text(
                value.get(identity_field), f"value.{identity_field}"
            )
            if embedded_id != logical_id:
                raise SchemaError(
                    "operation logical_id differs from the embedded object ID",
                    details={
                        "logical_id": logical_id,
                        "embedded_id": embedded_id,
                        "identity_field": identity_field,
                    },
                )
        previous_version_id = heads.get(logical_id)
        if previous_version_id is not None:
            previous_value = versions.get(previous_version_id)
            if previous_value is None:
                raise ReferenceError(
                    "previous logical head version is unavailable",
                    details={"logical_id": logical_id},
                )
            previous_schema_name = self._schema_name(
                previous_value, "previous value"
            )
            if previous_schema_name != schema_name:
                raise SchemaError(
                    "logical identity cannot change schema family",
                    details={
                        "logical_id": logical_id,
                        "previous_schema": previous_schema_name,
                        "new_schema": schema_name,
                    },
                )
        if schema_name == "source-artifact":
            new_content_hash = _text(
                value.get("content_hash"), "source-artifact.content_hash"
            )
            for previous in versions.values():
                if (
                    previous.get("schema") == "source-artifact/0.1"
                    and previous.get("artifact_id") == logical_id
                    and previous.get("content_hash") != new_content_hash
                ):
                    raise SchemaError(
                        "SourceArtifact content_hash is immutable for a logical ID",
                        details={"logical_id": logical_id},
                    )
        actual = self.codec.document_hash(value)
        if not hmac.compare_digest(actual, version_id):
            raise HashMismatchError(
                "operation version_id does not match value",
                details={
                    "logical_id": logical_id,
                    "expected": version_id,
                    "actual": actual,
                },
            )
        existing = versions.get(version_id)
        if existing is not None and self.codec.canonical_bytes(
            existing
        ) != self.codec.canonical_bytes(value):
            raise HashMismatchError("version hash is bound to different content")
        versions[version_id] = deepcopy(dict(value))
        new_versions[version_id] = deepcopy(dict(value))
        heads[logical_id] = version_id
        retired.discard(logical_id)

    def _resolve(
        self,
        logical_id: str,
        heads: Mapping[str, str],
        versions: Mapping[str, JSONMapping],
    ) -> JSONMapping:
        version_id = heads.get(logical_id)
        if version_id is None:
            raise ReferenceError(
                "logical reference is not active",
                details={"logical_id": logical_id},
            )
        value = versions.get(version_id)
        if value is None:
            raise ReferenceError(
                "active object version is unavailable",
                details={"logical_id": logical_id, "version_id": version_id},
            )
        return value

    def _schema_name(self, value: JSONMapping, name: str) -> str:
        schema = _text(value.get("schema"), f"{name}.schema")
        return schema.split("/", 1)[0]

    def _require_version_schema(
        self,
        value: JSONMapping,
        expected_schema_name: str,
        name: str,
    ) -> None:
        actual = self._schema_name(value, name)
        if actual != expected_schema_name:
            raise ReferenceError(
                "reference kind differs from referenced object schema",
                details={
                    "reference": name,
                    "expected_schema": expected_schema_name,
                    "actual_schema": actual,
                },
            )

    def _resolve_object_ref(
        self,
        reference: JSONMapping,
        heads: Mapping[str, str],
        versions: Mapping[str, JSONMapping],
        name: str,
    ) -> JSONMapping:
        logical_id = _text(reference.get("id"), f"{name}.id")
        pinned_version = reference.get("version_id")
        if pinned_version is None:
            value = self._resolve(logical_id, heads, versions)
        else:
            pinned_version = _text(pinned_version, f"{name}.version_id")
            value = versions.get(pinned_version)
            if value is None:
                raise ReferenceError(
                    "pinned object version is unavailable",
                    details={
                        "logical_id": logical_id,
                        "version_id": pinned_version,
                    },
                )
            schema_name = self._schema_name(value, name)
            identity_field = IDENTITY_FIELDS.get(schema_name)
            if identity_field is not None and _text(
                value.get(identity_field), f"{name}.{identity_field}"
            ) != logical_id:
                raise ReferenceError(
                    "pinned version belongs to another logical object",
                    details={
                        "logical_id": logical_id,
                        "version_id": pinned_version,
                    },
                )

        kind = _text(reference.get("kind"), f"{name}.kind")
        if kind == "domain-object":
            if self._schema_name(value, name) in IDENTITY_FIELDS:
                raise ReferenceError(
                    "domain-object reference resolves to a kernel object",
                    details={"logical_id": logical_id},
                )
        else:
            expected_schema = OBJECT_KIND_SCHEMAS.get(kind)
            if expected_schema is None:
                raise SchemaError(
                    "unsupported object reference kind",
                    details={"kind": kind},
                )
            self._require_version_schema(value, expected_schema, name)
        return value
    def _security_rank(self, value: JSONMapping) -> int | None:
        security = value.get("security")
        if security is None:
            return None
        if not isinstance(security, Mapping):
            raise SchemaError("security must be an object")
        classification = security.get("classification")
        if classification not in SECURITY_RANK:
            raise SchemaError("unsupported security classification")
        return SECURITY_RANK[classification]

    def _require_no_security_downgrade(
        self,
        value: JSONMapping,
        referenced_values: Sequence[JSONMapping],
        *,
        inherited_rank: int,
    ) -> None:
        own_rank = self._security_rank(value)
        effective_rank = inherited_rank if own_rank is None else own_rank
        source_ranks = [
            inherited_rank if rank is None else rank
            for source in referenced_values
            for rank in (self._security_rank(source),)
        ]
        if source_ranks and effective_rank < max(source_ranks):
            raise SecurityDowngradeError(
                "derived object has weaker security classification",
                details={
                    "required_rank": max(source_ranks),
                    "actual_rank": effective_rank,
                    "inherited": own_rank is None,
                },
            )

    def _validate_value_references(
        self,
        value: JSONMapping,
        heads: Mapping[str, str],
        versions: Mapping[str, JSONMapping],
        *,
        inherited_rank: int,
    ) -> None:
        schema_name = self._schema_name(value, "value")
        referenced: list[JSONMapping] = []

        if schema_name == "observation":
            source = self._resolve(
                _text(
                    value.get("source_artifact_id"),
                    "observation.source_artifact_id",
                ),
                heads,
                versions,
            )
            self._require_version_schema(
                source, "source-artifact", "observation.source_artifact_id"
            )
            referenced.append(source)
        elif schema_name == "evidence-link":
            for field in ("source", "target"):
                reference = _mapping(value.get(field), f"evidence-link.{field}")
                kind = _text(
                    reference.get("kind"), f"evidence-link.{field}.kind"
                )
                allowed_kinds = (
                    {"observation", "claim"}
                    if field == "source"
                    else {"claim"}
                )
                if kind not in allowed_kinds:
                    raise ReferenceError(
                        "evidence-link endpoint has an incompatible kind",
                        details={
                            "field": field,
                            "kind": kind,
                            "allowed": sorted(allowed_kinds),
                        },
                    )
                referenced.append(
                    self._resolve_object_ref(
                        reference,
                        heads,
                        versions,
                        f"evidence-link.{field}",
                    )
                )
            confidence_id = value.get("confidence_statement_id")
            if confidence_id is not None:
                confidence = self._resolve(
                    _text(
                        confidence_id,
                        "evidence-link.confidence_statement_id",
                    ),
                    heads,
                    versions,
                )
                self._require_version_schema(
                    confidence,
                    "confidence-statement",
                    "evidence-link.confidence_statement_id",
                )
                referenced.append(confidence)
        elif schema_name == "confidence-statement":
            target = _mapping(value.get("target"), "confidence.target")
            referenced.append(
                self._resolve_object_ref(
                    target,
                    heads,
                    versions,
                    "confidence.target",
                )
            )
            if value.get("kind") == "probability" and not isinstance(
                value.get("calibration"), Mapping
            ):
                raise CalibrationError(
                    "probability requires a calibration record"
                )
        elif schema_name == "verification-result":
            for version_id in _array(
                value.get("input_version_ids"),
                "verification.input_version_ids",
            ):
                version_id = _text(version_id, "verification input version")
                referenced_value = versions.get(version_id)
                if referenced_value is None:
                    raise ReferenceError(
                        "verification input version is unavailable",
                        details={"version_id": version_id},
                    )
                referenced.append(referenced_value)
        elif schema_name == "hypothesis-branch":
            for field, expected_schema in (
                ("claim_version_ids", "claim"),
                ("evidence_link_version_ids", "evidence-link"),
            ):
                for version_id in _array(value.get(field), f"hypothesis.{field}"):
                    version_id = _text(version_id, f"hypothesis.{field} item")
                    referenced_value = versions.get(version_id)
                    if referenced_value is None:
                        raise ReferenceError(
                            "hypothesis object version is unavailable",
                            details={"version_id": version_id},
                        )
                    self._require_version_schema(
                        referenced_value,
                        expected_schema,
                        f"hypothesis.{field}",
                    )
                    referenced.append(referenced_value)
        elif schema_name == "decision-record":
            target = _mapping(value.get("target"), "decision.target")
            referenced.append(
                self._resolve_object_ref(
                    target,
                    heads,
                    versions,
                    "decision.target",
                )
            )
        self._require_no_security_downgrade(
            value, referenced, inherited_rank=inherited_rank
        )
    def _validate_derivation_dag(
        self,
        heads: Mapping[str, str],
        versions: Mapping[str, JSONMapping],
    ) -> None:
        graph: dict[str, set[str]] = {}
        for version_id in heads.values():
            value = versions.get(version_id)
            if not isinstance(value, Mapping):
                continue
            if (
                value.get("schema") == "evidence-link/0.1"
                and value.get("polarity") == "derived-from"
            ):
                source = _mapping(value.get("source"), "link.source")
                target = _mapping(value.get("target"), "link.target")
                source_id = _text(source.get("id"), "link.source.id")
                target_id = _text(target.get("id"), "link.target.id")
                graph.setdefault(source_id, set()).add(target_id)

        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(node: str) -> None:
            if node in visiting:
                raise ReferenceError(
                    "derived-from relation contains a cycle",
                    details={"logical_id": node},
                )
            if node in visited:
                return
            visiting.add(node)
            for child in sorted(graph.get(node, ())):
                visit(child)
            visiting.remove(node)
            visited.add(node)

        for node in sorted(graph):
            visit(node)

    def _validate_delta_declarations(
        self,
        delta: JSONMapping,
        heads: Mapping[str, str],
        versions: Mapping[str, JSONMapping],
    ) -> None:
        operations = [
            _mapping(item, "operation")
            for item in _array(delta.get("operations"), "operations")
        ]
        mutated_claims: set[str] = set()
        recorded_verifications: set[str] = set()
        for operation in operations:
            kind = operation.get("kind")
            logical_id = operation.get("logical_id")
            if kind == "put-version" and operation.get("object_type") == "claim":
                mutated_claims.add(_text(logical_id, "operation.logical_id"))
            elif kind == "retire" and isinstance(logical_id, str):
                for value in versions.values():
                    if (
                        value.get("schema") == "claim/0.1"
                        and value.get("claim_id") == logical_id
                    ):
                        mutated_claims.add(logical_id)
                        break
            elif kind == "record-verification":
                recorded_verifications.add(
                    _text(logical_id, "operation.logical_id")
                )

        raw_claims = [
            _text(item, "affected claim ID")
            for item in _array(
                delta.get("affected_claim_ids"), "affected_claim_ids"
            )
        ]
        if len(raw_claims) != len(set(raw_claims)):
            raise SchemaError("affected_claim_ids must be unique")
        declared_claims = set(raw_claims)
        if not mutated_claims.issubset(declared_claims):
            raise SchemaError(
                "affected_claim_ids omits a mutated claim",
                details={"missing": sorted(mutated_claims - declared_claims)},
            )
        for logical_id in declared_claims - mutated_claims:
            version_id = heads.get(logical_id)
            value = versions.get(version_id) if version_id is not None else None
            if value is None or value.get("schema") != "claim/0.1":
                raise ReferenceError(
                    "affected_claim_ids contains a non-claim",
                    details={"logical_id": logical_id},
                )

        raw_verifications = [
            _text(item, "verification result ID")
            for item in _array(
                delta.get("verification_result_ids"),
                "verification_result_ids",
            )
        ]
        if len(raw_verifications) != len(set(raw_verifications)):
            raise SchemaError("verification_result_ids must be unique")
        if set(raw_verifications) != recorded_verifications:
            raise SchemaError(
                "verification_result_ids differs from recorded verifications",
                details={
                    "declared": sorted(raw_verifications),
                    "recorded": sorted(recorded_verifications),
                },
            )

        raw_digests = [
            _text(item, "source artifact digest")
            for item in _array(
                delta.get("source_artifact_digests"),
                "source_artifact_digests",
            )
        ]
        if len(raw_digests) != len(set(raw_digests)):
            raise SchemaError("source_artifact_digests must be unique")
        available_digests = {
            _text(value.get("content_hash"), "source-artifact.content_hash")
            for value in versions.values()
            if value.get("schema") == "source-artifact/0.1"
        }
        unknown_digests = set(raw_digests) - available_digests
        if unknown_digests:
            raise ReferenceError(
                "source_artifact_digests contains an unavailable digest",
                details={"digests": sorted(unknown_digests)},
            )
    def validate_materialized_state(
        self,
        *,
        heads: Mapping[str, str],
        versions: Mapping[str, JSONMapping],
        inherited_classification: str,
    ) -> None:
        if inherited_classification not in SECURITY_RANK:
            raise SchemaError("unsupported state security classification")
        inherited_rank = SECURITY_RANK[inherited_classification]
        checked_versions: dict[str, JSONMapping] = {}
        for version_id, raw_value in versions.items():
            version_id = _text(version_id, "version ID")
            value = _mapping(raw_value, "version value")
            self.codec.verify_document_hash(version_id, value)
            checked_versions[version_id] = value

        checked_heads: dict[str, str] = {}
        for logical_id, version_id in heads.items():
            logical_id = _text(logical_id, "logical ID")
            version_id = _text(version_id, "version ID")
            value = checked_versions.get(version_id)
            if value is None:
                raise ReferenceError(
                    "active object version is unavailable",
                    details={
                        "logical_id": logical_id,
                        "version_id": version_id,
                    },
                )
            schema_name = self._schema_name(value, "active value")
            identity_field = IDENTITY_FIELDS.get(schema_name)
            if identity_field is not None and _text(
                value.get(identity_field), f"active value.{identity_field}"
            ) != logical_id:
                raise ReferenceError(
                    "active logical ID differs from embedded object identity",
                    details={
                        "logical_id": logical_id,
                        "identity_field": identity_field,
                    },
                )
            object_rank = self._security_rank(value)
            if object_rank is not None and object_rank > inherited_rank:
                raise SecurityDowngradeError(
                    "state security is weaker than an active object",
                    details={
                        "logical_id": logical_id,
                        "state_rank": inherited_rank,
                        "object_rank": object_rank,
                    },
                )
            checked_heads[logical_id] = version_id

        for logical_id, version_id in sorted(checked_heads.items()):
            self._validate_value_references(
                checked_versions[version_id],
                checked_heads,
                checked_versions,
                inherited_rank=inherited_rank,
            )
        self._validate_derivation_dag(checked_heads, checked_versions)

    def verify(
        self,
        delta: JSONMapping,
        *,
        parent_snapshots: Sequence[JSONMapping],
        known_versions: Mapping[str, JSONMapping],
        parent_known_versions: Sequence[
            Mapping[str, JSONMapping]
        ] | None = None,
    ) -> VerifiedApplication:
        """Return a fully materialized, immutable application plan."""

        delta = deepcopy(dict(_mapping(delta, "delta")))
        self.validate_envelope(delta)
        parent_snapshots = tuple(
            deepcopy(dict(_mapping(item, "parent snapshot")))
            for item in parent_snapshots
        )
        parent_hashes = self._verify_parents(delta, parent_snapshots)

        parent_rank = max(
            SECURITY_RANK[_classification(snapshot, "parent snapshot")]
            for snapshot in parent_snapshots
        )
        delta_rank = SECURITY_RANK[_classification(delta, "delta")]
        if delta_rank < parent_rank:
            raise SecurityDowngradeError(
                "delta security is weaker than a parent snapshot"
            )

        if parent_known_versions is None:
            if len(parent_snapshots) != 1:
                raise SchemaError(
                    "multi-parent verification requires per-parent version contexts"
                )
            parent_version_contexts = (known_versions,)
        else:
            parent_version_contexts = tuple(parent_known_versions)
            if len(parent_version_contexts) != len(parent_snapshots):
                raise SchemaError(
                    "parent version-context count differs from parent count"
                )

        reachable_versions: dict[str, JSONMapping] = {}
        normalized_contexts: list[dict[str, JSONMapping]] = []
        for context_index, raw_context in enumerate(parent_version_contexts):
            context = _mapping(
                raw_context,
                f"parent_known_versions[{context_index}]",
            )
            normalized: dict[str, JSONMapping] = {}
            for raw_version_id, raw_value in context.items():
                version_id = _text(
                    raw_version_id,
                    f"parent_known_versions[{context_index}] version ID",
                )
                value = deepcopy(
                    dict(
                        _mapping(
                            raw_value,
                            f"parent_known_versions[{context_index}]"
                            f"[{version_id}]",
                        )
                    )
                )
                actual_version_id = self.codec.document_hash(value)
                if not hmac.compare_digest(actual_version_id, version_id):
                    raise HashMismatchError(
                        "parent context version ID does not match content",
                        details={
                            "version_id": version_id,
                            "actual": actual_version_id,
                        },
                    )
                existing = reachable_versions.get(version_id)
                if (
                    existing is not None
                    and self.codec.canonical_bytes(existing)
                    != self.codec.canonical_bytes(value)
                ):
                    raise HashMismatchError(
                        "parent contexts bind one version ID to different content"
                    )
                normalized[version_id] = value
                reachable_versions[version_id] = value
            normalized_contexts.append(normalized)
        parent_version_contexts = tuple(normalized_contexts)

        supplied_versions = {
            _text(version_id, "known_versions version ID"): deepcopy(
                dict(_mapping(value, f"known_versions[{version_id}]"))
            )
            for version_id, value in _mapping(
                known_versions, "known_versions"
            ).items()
        }
        supplied_ids = set(supplied_versions)
        reachable_ids = set(reachable_versions)
        if supplied_ids != reachable_ids:
            raise ReferenceError(
                "known_versions must equal the union of parent contexts",
                details={
                    "unreachable": sorted(supplied_ids - reachable_ids),
                    "missing": sorted(reachable_ids - supplied_ids),
                },
            )
        for version_id, value in supplied_versions.items():
            if self.codec.canonical_bytes(
                value
            ) != self.codec.canonical_bytes(reachable_versions[version_id]):
                raise HashMismatchError(
                    "known_versions differs from its parent context",
                    details={"version_id": version_id},
                )

        for parent_snapshot, parent_versions in zip(
            parent_snapshots, parent_version_contexts, strict=True
        ):
            parent_heads = _mapping(
                parent_snapshot.get("object_heads"), "parent.object_heads"
            )
            parent_retired = {
                _text(item, "parent retired logical ID")
                for item in _array(
                    parent_snapshot.get("retired_logical_ids", []),
                    "parent.retired_logical_ids",
                )
            }
            overlap = parent_retired.intersection(parent_heads)
            if overlap:
                raise SchemaError(
                    "parent has logical IDs both active and retired",
                    details={"logical_ids": sorted(overlap)},
                )
            self.validate_materialized_state(
                heads=parent_heads,
                versions=parent_versions,
                inherited_classification=_mapping(
                    parent_snapshot.get("security"), "parent.security"
                )["classification"],
            )

        heads, retired, _ = self._merge_parent_state(delta, parent_snapshots)
        versions: dict[str, JSONMapping] = {
            version_id: deepcopy(dict(value))
            for version_id, value in reachable_versions.items()
        }
        new_versions: dict[str, JSONMapping] = {}
        touched: set[str] = set()

        for raw_operation in _array(delta["operations"], "operations"):
            operation = _mapping(raw_operation, "operation")
            kind = _text(operation.get("kind"), "operation.kind")
            if kind == "merge-branch":
                continue
            logical_id = _text(operation.get("logical_id"), "operation.logical_id")
            if logical_id in touched:
                raise SchemaError(
                    "a logical ID may be mutated only once per delta",
                    details={"logical_id": logical_id},
                )
            touched.add(logical_id)

            if kind == "put-version":
                schema_ref = _text(
                    operation.get("schema_ref"), "operation.schema_ref"
                )
                object_type = _text(
                    operation.get("object_type"), "operation.object_type"
                )
                schema_name = schema_ref.split("/", 1)[0]
                if (
                    schema_name in IDENTITY_FIELDS
                    and object_type != schema_name
                ):
                    raise SchemaError(
                        "operation object_type differs from schema_ref"
                    )
                self._install_value(
                    logical_id=logical_id,
                    version_id=_text(
                        operation.get("version_id"), "operation.version_id"
                    ),
                    value=_mapping(operation.get("value"), "operation.value"),
                    heads=heads,
                    retired=retired,
                    versions=versions,
                    new_versions=new_versions,
                    schema_ref=schema_ref,
                )
            elif kind == "relate":
                self._install_value(
                    logical_id=logical_id,
                    version_id=_text(
                        operation.get("version_id"), "operation.version_id"
                    ),
                    value=_mapping(
                        operation.get("relation"), "operation.relation"
                    ),
                    heads=heads,
                    retired=retired,
                    versions=versions,
                    new_versions=new_versions,
                    schema_ref="evidence-link/0.1",
                )
            elif kind == "record-verification":
                self._install_value(
                    logical_id=logical_id,
                    version_id=_text(
                        operation.get("version_id"), "operation.version_id"
                    ),
                    value=_mapping(
                        operation.get("verification"),
                        "operation.verification",
                    ),
                    heads=heads,
                    retired=retired,
                    versions=versions,
                    new_versions=new_versions,
                    schema_ref="verification-result/0.1",
                )
            elif kind == "record-decision":
                self._install_value(
                    logical_id=logical_id,
                    version_id=_text(
                        operation.get("version_id"), "operation.version_id"
                    ),
                    value=_mapping(
                        operation.get("decision"), "operation.decision"
                    ),
                    heads=heads,
                    retired=retired,
                    versions=versions,
                    new_versions=new_versions,
                    schema_ref="decision-record/0.1",
                )
            elif kind in {"retire", "unrelate"}:
                if logical_id not in heads:
                    raise ReferenceError(
                        "cannot retire an inactive logical ID",
                        details={"logical_id": logical_id},
                    )
                if kind == "unrelate":
                    current = self._resolve(logical_id, heads, versions)
                    self._require_version_schema(
                        current,
                        "evidence-link",
                        "unrelate.logical_id",
                    )
                _text(operation.get("reason"), "operation.reason")
                heads.pop(logical_id)
                retired.add(logical_id)
            else:
                raise SchemaError(f"unsupported operation: {kind}")

        self.validate_materialized_state(
            heads=heads,
            versions=versions,
            inherited_classification=_mapping(
                delta.get("security"), "delta.security"
            )["classification"],
        )
        self._validate_delta_declarations(delta, heads, versions)

        snapshot = {
            "schema": "evidence-snapshot/0.1",
            "project_id": delta["project_id"],
            "branch_id": delta["branch_id"],
            "revision": delta["new_revision"],
            # Sorting makes a conflict-free merge independent of parent order.
            "parent_snapshot_hashes": sorted(parent_hashes),
            "object_heads": dict(sorted(heads.items())),
            "retired_logical_ids": sorted(retired),
            "created_at": delta["created_at"],
            "security": deepcopy(delta["security"]),
        }
        snapshot_hash = self.codec.document_hash(snapshot)
        expected_result = _text(
            delta["result_snapshot_hash"], "result_snapshot_hash"
        )
        if not hmac.compare_digest(snapshot_hash, expected_result):
            raise ReplayResultError(
                "materialized snapshot hash differs from delta",
                details={
                    "expected": expected_result,
                    "actual": snapshot_hash,
                },
            )

        new_version_bytes = tuple(
            (version_id, self.codec.canonical_bytes(value))
            for version_id, value in sorted(new_versions.items())
        )
        return VerifiedApplication(
            delta_id=delta["delta_id"],
            branch_id=delta["branch_id"],
            fingerprint=self.fingerprint(delta),
            delta_bytes=self.codec.canonical_bytes(delta),
            snapshot_bytes=self.codec.canonical_bytes(snapshot),
            snapshot_hash=snapshot_hash,
            parent_hashes=tuple(sorted(parent_hashes)),
            new_versions=new_version_bytes,
            touched_logical_ids=tuple(sorted(touched)),
        )


__all__ = [
    "EvidenceDeltaVerifier",
    "SUPPORTED_OPERATIONS",
    "VerifiedApplication",
]
