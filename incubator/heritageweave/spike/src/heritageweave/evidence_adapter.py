"""Evidence-kernel adapter for the bounded synthetic HeritageWeave spike.

The geometry/domain package deliberately has no dependency on the experimental
evidence kernel.  This module is the only translation boundary: it turns one
``SyntheticDataset`` plus one ``ReconstructionResult`` into a deterministic
two-revision evidence history and verifies that history by replaying it.

The adapter is intentionally synthetic-only.  If byte-level ingest metadata is
not present on a fragment, the corresponding ``SourceArtifact`` hashes a
canonical source descriptor, never a fictitious raster byte stream.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import fields, is_dataclass
import re
from typing import Any

from evidence_kernel_ref import CanonicalCodec, EvidenceStore

from .models import (
    EvidenceChannel,
    Fragment,
    Homography,
    InterfaceObservation,
    JoinHypothesis,
    ReconstructionBranch,
    ReconstructionResult,
    SyntheticDataset,
)


DEFAULT_CREATED_AT = "2026-07-24T00:00:00Z"
DEFAULT_CURATOR_ID = "actor:heritage-curator"
SECURITY = {
    "classification": "public",
    "labels": ["heritageweave", "synthetic-spike"],
}
SHA256_RE = re.compile(r"^sha256:[a-f0-9]{64}$")


def _json_value(value: Any) -> Any:
    """Convert a bounded domain value to canonical-JSON-compatible data."""

    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if is_dataclass(value):
        return {
            field.name: _json_value(getattr(value, field.name))
            for field in fields(value)
        }
    if isinstance(value, Mapping):
        return {
            str(key): _json_value(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (set, frozenset)):
        converted = [_json_value(item) for item in value]
        return sorted(converted, key=repr)
    if isinstance(value, Sequence) and not isinstance(
        value, (str, bytes, bytearray)
    ):
        return [_json_value(item) for item in value]
    raise TypeError(f"value is not JSON-compatible: {type(value).__name__}")


def _raw_json_hash(codec: CanonicalCodec, value: Any) -> str:
    return codec.raw_hash(codec.canonical_bytes(_json_value(value)))


def _algorithm_run(
    codec: CanonicalCodec,
    dataset: SyntheticDataset,
    *,
    retained_branch_count: int,
) -> dict[str, Any]:
    return {
        "algorithm_id": "heritageweave.synthetic-evidence-projection",
        "version": "0.1.0",
        "implementation_digest": codec.raw_hash(
            "heritageweave-spike/evidence-adapter/0.1"
        ),
        "parameters_digest": _raw_json_hash(
            codec,
            {
                "dataset_id": dataset.id,
                "fragment_ids": sorted(fragment.id for fragment in dataset.fragments),
                "score_semantics": "uncalibrated-rank",
                "retained_branch_count": retained_branch_count,
                "engine_configuration": "not-carried-by-reconstruction-result",
            },
        ),
        "environment_digest": codec.raw_hash(
            "heritageweave-spike/stdlib-only-environment/0.1"
        ),
        "reproducibility": "deterministic",
        "run_id": f"run:heritage:{dataset.id}",
    }


def _channel_value(channel: EvidenceChannel) -> dict[str, Any]:
    value: dict[str, Any] = {
        "status": channel.status,
        "details": _json_value(channel.details),
    }
    if channel.rank_score is not None:
        value["rank_score"] = channel.rank_score
    if channel.reason is not None:
        value["reason"] = channel.reason
    return value


def _homography_value(homography: Homography) -> dict[str, Any]:
    return {
        "matrix": list(homography.matrix),
        "matrix_layout": "row-major",
        "mapping": "source-local-to-target-or-document",
        "normalization": "h33-equals-1",
        "fit_inlier_ids": list(homography.inlier_ids),
        "held_out_evaluation_ids": list(homography.evaluation_ids),
        "residuals_px": dict(sorted(homography.residuals.items())),
    }


def _source_descriptor(
    dataset: SyntheticDataset,
    fragment: Fragment,
) -> dict[str, Any]:
    return {
        "schema": "org.svend4.heritageweave/source-descriptor/0.1",
        "dataset_id": dataset.id,
        "fragment_id": fragment.id,
        "source_uri": fragment.source_uri,
        "width_px": fragment.width,
        "height_px": fragment.height,
        "provenance": _json_value(fragment.provenance),
    }


def _artifact_for_fragment(
    codec: CanonicalCodec,
    dataset: SyntheticDataset,
    fragment: Fragment,
    *,
    created_at: str,
) -> tuple[str, dict[str, Any]]:
    descriptor = _source_descriptor(dataset, fragment)
    descriptor_bytes = codec.canonical_bytes(descriptor)
    provenance = fragment.provenance
    supplied_hash = provenance.get("content_hash")
    content_hash = (
        supplied_hash
        if isinstance(supplied_hash, str) and SHA256_RE.fullmatch(supplied_hash)
        else codec.raw_hash(descriptor_bytes)
    )
    supplied_size = provenance.get("byte_size")
    byte_size = (
        supplied_size
        if isinstance(supplied_size, int)
        and not isinstance(supplied_size, bool)
        and supplied_size >= 0
        else len(descriptor_bytes)
    )
    media_type = provenance.get("media_type")
    if not isinstance(media_type, str) or not media_type.strip():
        media_type = "application/vnd.org.svend4.heritageweave.fragment+json"
    acquired_at = provenance.get("acquired_at")
    if not isinstance(acquired_at, str) or not acquired_at.strip():
        acquired_at = created_at

    artifact_id = f"artifact:{fragment.id}"
    artifact: dict[str, Any] = {
        "schema": "source-artifact/0.1",
        "artifact_id": artifact_id,
        "content_hash": content_hash,
        "media_type": media_type,
        "byte_size": byte_size,
        "storage_ref": {
            "uri": fragment.source_uri,
            "immutable": True,
        },
        "provenance": {
            "acquired_at": acquired_at,
            "actor": {
                "actor_id": "actor:heritage-synthetic-source",
                "kind": "service",
                "role": "fixture-materializer",
            },
            "source_description": (
                f"Synthetic immutable source leaf for {fragment.id}; "
                "descriptor hashing is used when raster byte metadata is absent."
            ),
        },
        "security": deepcopy(SECURITY),
        "extensions": {
            "org.svend4.heritageweave/source-descriptor": descriptor,
        },
    }
    license_name = provenance.get("license")
    if isinstance(license_name, str) and license_name.strip():
        artifact["provenance"]["license"] = license_name
    return artifact_id, artifact


def _fragment_payload(fragment: Fragment) -> dict[str, Any]:
    return {
        "schema": "org.svend4.heritageweave/fragment/0.1",
        "fragment_id": fragment.id,
        "coordinate_frame": "fragment-local-pixel-center",
        "width_px": fragment.width,
        "height_px": fragment.height,
        "contour": [[point.x, point.y] for point in fragment.contour],
        "keypoints": [
            {
                "keypoint_id": keypoint.id,
                "point": [keypoint.point.x, keypoint.point.y],
                "descriptor": list(keypoint.descriptor),
                "interface_id": keypoint.interface_id,
            }
            for keypoint in fragment.keypoints
        ],
        "interface_ids": [interface.id for interface in fragment.interfaces],
        "channels": {
            name: _channel_value(channel)
            for name, channel in sorted(fragment.channels.items())
        },
        "provenance": _json_value(fragment.provenance),
    }


def _fragment_observation(
    codec: CanonicalCodec,
    fragment: Fragment,
    artifact_id: str,
    run: Mapping[str, Any],
) -> tuple[str, dict[str, Any]]:
    payload = _fragment_payload(fragment)
    observation_id = f"observation:{fragment.id}"
    observation = {
        "schema": "observation/0.1",
        "observation_id": observation_id,
        "source_artifact_id": artifact_id,
        "selector": {
            "schema": "org.svend4.heritageweave/fragment-selector/0.1",
            "value": {
                "fragment_id": fragment.id,
                "coordinate_frame": "fragment-local-pixel-center",
                "contour": payload["contour"],
            },
        },
        "extractor": deepcopy(dict(run)),
        "payload_schema": payload["schema"],
        "payload_hash": _raw_json_hash(codec, payload),
        "payload": payload,
        "security": deepcopy(SECURITY),
    }
    return observation_id, observation


def _interface_observation(
    codec: CanonicalCodec,
    fragment: Fragment,
    interface: InterfaceObservation,
    artifact_id: str,
    run: Mapping[str, Any],
) -> tuple[str, dict[str, Any]]:
    payload = {
        "schema": "org.svend4.heritageweave/interface-observation/0.1",
        "interface_id": interface.id,
        "fragment_id": fragment.id,
        "name": interface.name,
        "coordinate_frame": "fragment-local-pixel-center",
        "contour": [[point.x, point.y] for point in interface.contour],
        "keypoint_ids": list(interface.keypoint_ids),
        "channels": {
            name: _channel_value(channel)
            for name, channel in sorted(fragment.channels.items())
        },
    }
    observation_id = f"observation:{interface.id}"
    observation = {
        "schema": "observation/0.1",
        "observation_id": observation_id,
        "source_artifact_id": artifact_id,
        "selector": {
            "schema": "org.svend4.heritageweave/interface-selector/0.1",
            "value": {
                "fragment_id": fragment.id,
                "interface_id": interface.id,
                "contour": payload["contour"],
            },
        },
        "extractor": deepcopy(dict(run)),
        "payload_schema": payload["schema"],
        "payload_hash": _raw_json_hash(codec, payload),
        "payload": payload,
        "security": deepcopy(SECURITY),
    }
    return observation_id, observation


def _put_operation(
    codec: CanonicalCodec,
    *,
    op_id: str,
    logical_id: str,
    object_type: str,
    value: Mapping[str, Any],
) -> tuple[dict[str, Any], str]:
    materialized = deepcopy(dict(value))
    version_id = codec.document_hash(materialized)
    return (
        {
            "op_id": op_id,
            "kind": "put-version",
            "logical_id": logical_id,
            "object_type": object_type,
            "schema_ref": materialized["schema"],
            "version_id": version_id,
            "value": materialized,
        },
        version_id,
    )


def _fragment_by_id(dataset: SyntheticDataset) -> dict[str, Fragment]:
    return {fragment.id: fragment for fragment in dataset.fragments}


def _interface_id_for_join(
    fragment: Fragment,
    join: JoinHypothesis,
    *,
    source: bool,
) -> str:
    known_interfaces = {interface.id for interface in fragment.interfaces}
    model_interface_id = (
        join.source_interface_id if source else join.target_interface_id
    )
    if model_interface_id not in known_interfaces:
        raise ValueError(
            f"join {join.id!r} references interface "
            f"{model_interface_id!r} outside fragment {fragment.id!r}"
        )
    return model_interface_id



def _join_extension(
    join: JoinHypothesis,
    *,
    source_observation_version: str,
    target_observation_version: str,
    source_interface_id: str,
    target_interface_id: str,
) -> dict[str, Any]:
    return {
        "join_id": join.id,
        "source_fragment_id": join.source_fragment_id,
        "target_fragment_id": join.target_fragment_id,
        "source_fragment_observation_version_id": source_observation_version,
        "target_fragment_observation_version_id": target_observation_version,
        "source_interface_id": source_interface_id,
        "target_interface_id": target_interface_id,
        "homography": _homography_value(join.homography),
        "correspondences": [
            {
                "correspondence_id": correspondence.id,
                "source_keypoint_id": correspondence.source_keypoint_id,
                "target_keypoint_id": correspondence.target_keypoint_id,
                "source_point": [
                    correspondence.source_point.x,
                    correspondence.source_point.y,
                ],
                "target_point": [
                    correspondence.target_point.x,
                    correspondence.target_point.y,
                ],
                "descriptor_distance": correspondence.descriptor_distance,
            }
            for correspondence in join.correspondences
        ],
        "channels": {
            name: _channel_value(channel)
            for name, channel in sorted(join.channels.items())
        },
        "rank_score": join.rank_score,
        "score_semantics": "uncalibrated-rank",
        "evidence": _json_value(join.evidence),
    }


def _measurement_values(
    top_branches: Sequence[ReconstructionBranch],
    *,
    claim_count: int,
    unavailable_count: int,
) -> list[dict[str, Any]]:
    return [
        {"name": "top-branch-count", "value": len(top_branches), "unit": "count"},
        {"name": "join-claim-count", "value": claim_count, "unit": "count"},
        {
            "name": "unavailable-channel-count",
            "value": unavailable_count,
            "unit": "count",
        },
    ]


def adapt_reconstruction(
    dataset: SyntheticDataset,
    result: ReconstructionResult,
    *,
    curator_id: str = DEFAULT_CURATOR_ID,
    created_at: str = DEFAULT_CREATED_AT,
    tenant_id: str = "default",
) -> dict[str, Any]:
    """Commit and replay a deterministic D0/D1 HeritageWeave evidence case.

    D0 contains one immutable synthetic ``SourceArtifact`` per fragment, one
    fragment observation, and four interface observations per fragment.  D1
    contains the joins used by the top three reconstruction branches as Claims,
    their channel EvidenceLinks and raw-score ConfidenceStatements, the top
    three HypothesisBranches, one aggregate VerificationResult, and one curator
    DecisionRecord accepting the highest-ranked branch.
    """

    if not isinstance(dataset, SyntheticDataset):
        raise TypeError("dataset must be a SyntheticDataset")
    if not isinstance(result, ReconstructionResult):
        raise TypeError("result must be a ReconstructionResult")
    if not isinstance(curator_id, str) or not curator_id.strip():
        raise ValueError("curator_id must be a non-empty string")
    if not isinstance(created_at, str) or not created_at.strip():
        raise ValueError("created_at must be a non-empty string")
    if not result.branches:
        raise ValueError("result must contain at least one reconstruction branch")

    top_branches = sorted(
        result.branches,
        key=lambda item: (-item.rank_score, item.id),
    )[:3]
    codec = CanonicalCodec()
    store = EvidenceStore(codec=codec)
    run = _algorithm_run(
        codec,
        dataset,
        retained_branch_count=len(top_branches),
    )
    project_id = f"project:{dataset.id}"
    branch_id = "branch:main"

    initial_objects: list[dict[str, Any]] = []
    initial_heads: dict[str, str] = {}
    artifact_ids: list[str] = []
    fragment_observation_ids: list[str] = []
    interface_observation_ids: list[str] = []
    source_digests: list[str] = []
    fragment_observation_versions: dict[str, str] = {}
    interface_observation_versions: dict[str, str] = {}

    for fragment in sorted(dataset.fragments, key=lambda item: item.id):
        artifact_id, artifact = _artifact_for_fragment(
            codec, dataset, fragment, created_at=created_at
        )
        artifact_version = codec.document_hash(artifact)
        initial_objects.append(artifact)
        initial_heads[artifact_id] = artifact_version
        artifact_ids.append(artifact_id)
        source_digests.append(artifact["content_hash"])

        fragment_observation_id, fragment_observation = _fragment_observation(
            codec, fragment, artifact_id, run
        )
        fragment_version = codec.document_hash(fragment_observation)
        initial_objects.append(fragment_observation)
        initial_heads[fragment_observation_id] = fragment_version
        fragment_observation_ids.append(fragment_observation_id)
        fragment_observation_versions[fragment.id] = fragment_version

        for interface in sorted(fragment.interfaces, key=lambda item: item.id):
            observation_id, observation = _interface_observation(
                codec, fragment, interface, artifact_id, run
            )
            version_id = codec.document_hash(observation)
            initial_objects.append(observation)
            initial_heads[observation_id] = version_id
            interface_observation_ids.append(observation_id)
            interface_observation_versions[interface.id] = version_id

    initial_snapshot = {
        "schema": "evidence-snapshot/0.1",
        "project_id": project_id,
        "branch_id": branch_id,
        "revision": 0,
        "parent_snapshot_hashes": [],
        "object_heads": dict(sorted(initial_heads.items())),
        "retired_logical_ids": [],
        "created_at": created_at,
        "security": deepcopy(SECURITY),
    }
    initial_record = store.register_initial(
        initial_snapshot,
        objects=initial_objects,
        tenant_id=tenant_id,
    )


    joins_by_id = {join.id: join for join in result.hypotheses}
    selected_join_ids = sorted(
        {
            join_id
            for branch in top_branches
            for join_id in branch.join_ids
        }
    )
    missing_joins = sorted(set(selected_join_ids) - set(joins_by_id))
    if missing_joins:
        raise ValueError(f"top branches reference unknown joins: {missing_joins!r}")
    fragments_by_id = _fragment_by_id(dataset)

    operations: list[dict[str, Any]] = []
    result_heads = dict(initial_heads)
    claim_ids: list[str] = []
    claim_versions: dict[str, str] = {}
    link_ids: list[str] = []
    link_versions_by_join: dict[str, list[str]] = {}
    confidence_ids: list[str] = []
    unavailable_channels: dict[str, list[str]] = {}

    for join_id in selected_join_ids:
        join = joins_by_id[join_id]
        try:
            source_fragment = fragments_by_id[join.source_fragment_id]
            target_fragment = fragments_by_id[join.target_fragment_id]
        except KeyError as exc:
            raise ValueError(
                f"join {join.id!r} references an unknown fragment"
            ) from exc
        source_interface_id = _interface_id_for_join(
            source_fragment, join, source=True
        )
        target_interface_id = _interface_id_for_join(
            target_fragment, join, source=False
        )
        claim_id = f"claim:{join.id}"
        claim = {
            "schema": "claim/0.1",
            "claim_id": claim_id,
            "subject": {
                "namespace": "org.svend4.heritageweave",
                "type_uri": "urn:org.svend4.heritageweave:fragment-observation",
                "id": f"observation:{join.source_fragment_id}",
                "version_id": fragment_observation_versions[
                    join.source_fragment_id
                ],
            },
            "predicate": "heritage:compatible-adjacency",
            "object": {
                "reference": {
                    "namespace": "org.svend4.heritageweave",
                    "type_uri": (
                        "urn:org.svend4.heritageweave:fragment-observation"
                    ),
                    "id": f"observation:{join.target_fragment_id}",
                    "version_id": fragment_observation_versions[
                        join.target_fragment_id
                    ],
                }
            },
            "modality": "possible",
            "claimant": {
                "actor_id": "actor:heritage-reconstructor",
                "kind": "service",
                "role": "candidate-generator",
            },
            "created_at": created_at,
            "security": deepcopy(SECURITY),
            "extensions": {
                "org.svend4.heritageweave/join-hypothesis": _join_extension(
                    join,
                    source_observation_version=fragment_observation_versions[
                        join.source_fragment_id
                    ],
                    target_observation_version=fragment_observation_versions[
                        join.target_fragment_id
                    ],
                    source_interface_id=source_interface_id,
                    target_interface_id=target_interface_id,
                ),
            },
        }
        operation, claim_version = _put_operation(
            codec,
            op_id=f"op:put:{claim_id}",
            logical_id=claim_id,
            object_type="claim",
            value=claim,
        )
        operations.append(operation)
        result_heads[claim_id] = claim_version
        claim_ids.append(claim_id)
        claim_versions[join.id] = claim_version
        link_versions_by_join[join.id] = []

        unavailable = sorted(
            name
            for name, channel in join.channels.items()
            if channel.status == "unavailable"
        )
        if unavailable:
            unavailable_channels[join.id] = unavailable

        for channel_name, channel in sorted(join.channels.items()):
            if channel.status == "unavailable":
                continue
            link_id = f"link:{join.id}:{channel_name}"
            confidence_id = f"confidence:{join.id}:{channel_name}"
            relation = {
                "schema": "evidence-link/0.1",
                "link_id": link_id,
                "source": {
                    "kind": "observation",
                    "id": f"observation:{source_interface_id}",
                    "version_id": interface_observation_versions[
                        source_interface_id
                    ],
                },
                "target": {
                    "kind": "claim",
                    "id": claim_id,
                    "version_id": claim_version,
                },
                "polarity": "qualifies",
                "contribution": (
                    f"{channel_name} is an available, uncalibrated ranking "
                    f"channel for candidate join {join.id}."
                ),
                "method": deepcopy(run),
                "confidence_statement_id": confidence_id,
                "selector": {
                    "channel": channel_name,
                    "source_interface_id": source_interface_id,
                    "target_interface_id": target_interface_id,
                    "target_interface_observation_id": (
                        f"observation:{target_interface_id}"
                    ),
                },
                "security": deepcopy(SECURITY),
            }
            link_version = codec.document_hash(relation)
            operations.append(
                {
                    "op_id": f"op:relate:{join.id}:{channel_name}",
                    "kind": "relate",
                    "logical_id": link_id,
                    "version_id": link_version,
                    "relation": relation,
                }
            )
            result_heads[link_id] = link_version
            link_ids.append(link_id)
            link_versions_by_join[join.id].append(link_version)

            confidence = {
                "schema": "confidence-statement/0.1",
                "confidence_id": confidence_id,
                "target": {
                    "kind": "evidence-link",
                    "id": link_id,
                    "version_id": link_version,
                },
                "kind": "raw-score",
                "value": (
                    channel.rank_score
                    if channel.rank_score is not None
                    else join.rank_score
                ),
                "coverage": 1.0,
                "applicability": {
                    "domain": "heritageweave-synthetic-reconstruction",
                    "cohort": dataset.id,
                },
                "dependency_assumptions": [
                    "The value is a ranking signal, not a probability.",
                    "Unavailable channels were omitted rather than scored zero.",
                ],
                "created_at": created_at,
                "extensions": {
                    "org.svend4.heritageweave/channel": {
                        "name": channel_name,
                        "status": "available",
                    }
                },
            }
            confidence_operation, confidence_version = _put_operation(
                codec,
                op_id=f"op:put:{confidence_id}",
                logical_id=confidence_id,
                object_type="confidence-statement",
                value=confidence,
            )
            operations.append(confidence_operation)
            result_heads[confidence_id] = confidence_version
            confidence_ids.append(confidence_id)

    hypothesis_ids = [f"hypothesis:{branch.id}" for branch in top_branches]
    hypothesis_versions: dict[str, str] = {}
    for branch, hypothesis_id in zip(top_branches, hypothesis_ids, strict=True):
        placement_value = [
            {
                "fragment_id": fragment_id,
                "fragment_observation_version_id": (
                    fragment_observation_versions[fragment_id]
                ),
                "homography": _homography_value(placement.homography),
            }
            for fragment_id, placement in sorted(branch.placements.items())
        ]
        domain_value = {
            "branch_id": branch.id,
            "rank_score": branch.rank_score,
            "score_semantics": "uncalibrated-rank",
            "join_ids": list(branch.join_ids),
            "placements": placement_value,
            "diagnostics": _json_value(branch.diagnostics),
        }
        hypothesis = {
            "schema": "hypothesis-branch/0.1",
            "hypothesis_id": hypothesis_id,
            "branch_id": (
                branch.id if ":" in branch.id else f"branch:{branch.id}"
            ),
            "parent_hypothesis_ids": [],
            "claim_version_ids": [
                claim_versions[join_id] for join_id in branch.join_ids
            ],
            "evidence_link_version_ids": sorted(
                version_id
                for join_id in branch.join_ids
                for version_id in link_versions_by_join[join_id]
            ),
            "assumptions": [
                "All channel scores are uncalibrated ranking signals.",
                "Unavailable evidence channels do not contribute zero.",
                "Placements use row-major fragment-local-to-document homographies.",
            ],
            "domain_payload": {
                "schema": "org.svend4.heritageweave/reconstruction/0.1",
                "value_hash": _raw_json_hash(codec, domain_value),
                "value": domain_value,
            },
            "alternative_hypothesis_ids": [
                candidate_id
                for candidate_id in hypothesis_ids
                if candidate_id != hypothesis_id
            ],
            "contradiction_ids": [],
            "created_by": {
                "actor_id": "actor:heritage-reconstructor",
                "kind": "service",
                "role": "beam-search",
            },
            "created_at": created_at,
            "security": deepcopy(SECURITY),
        }
        operation, version_id = _put_operation(
            codec,
            op_id=f"op:put:{hypothesis_id}",
            logical_id=hypothesis_id,
            object_type="hypothesis-branch",
            value=hypothesis,
        )
        operations.append(operation)
        result_heads[hypothesis_id] = version_id
        hypothesis_versions[hypothesis_id] = version_id

    unavailable_count = sum(
        len(names) for names in unavailable_channels.values()
    )
    measurements = _measurement_values(
        top_branches,
        claim_count=len(claim_ids),
        unavailable_count=unavailable_count,
    )
    verification_id = f"verification:heritage:{dataset.id}"
    verification_output = {
        "schema": "org.svend4.heritageweave/verification-output/0.1",
        "dataset_id": dataset.id,
        "hypothesis_ids": hypothesis_ids,
        "measurements": measurements,
        "unavailable_channels": unavailable_channels,
    }
    verification_inputs = sorted(
        set(claim_versions.values())
        | {
            version_id
            for versions in link_versions_by_join.values()
            for version_id in versions
        }
        | set(hypothesis_versions.values())
    )
    if not verification_inputs:
        verification_inputs = sorted(fragment_observation_versions.values())
    verification = {
        "schema": "verification-result/0.1",
        "verification_id": verification_id,
        "verifier": deepcopy(run),
        "input_version_ids": verification_inputs,
        "status": "pass",
        "measurements": measurements,
        "ran_at": created_at,
        "output_hash": _raw_json_hash(codec, verification_output),
        "extensions": {
            "org.svend4.heritageweave/result": verification_output,
        },
    }
    verification_version = codec.document_hash(verification)
    operations.append(
        {
            "op_id": "op:record:heritage-verification",
            "kind": "record-verification",
            "logical_id": verification_id,
            "version_id": verification_version,
            "verification": verification,
        }
    )
    result_heads[verification_id] = verification_version

    selected_hypothesis_id = hypothesis_ids[0]
    decision_id = f"decision:heritage:{dataset.id}:accept-top-ranked"
    decision = {
        "schema": "decision-record/0.1",
        "decision_id": decision_id,
        "target": {
            "kind": "hypothesis",
            "id": selected_hypothesis_id,
            "version_id": hypothesis_versions[selected_hypothesis_id],
        },
        "action": "accept",
        "actor": {
            "actor_id": curator_id,
            "kind": "human",
            "role": "synthetic-spike-curator",
        },
        "rationale": (
            "Accept the highest-ranked synthetic reconstruction while retaining "
            "the other top-three hypotheses as explicit alternatives."
        ),
        "policy_refs": ["heritageweave.synthetic-review/0.1"],
        "decided_at": created_at,
        "extensions": {
            "org.svend4.heritageweave/decision-context": {
                "dataset_id": dataset.id,
                "verification_id": verification_id,
                "retained_alternative_ids": hypothesis_ids[1:],
            }
        },
    }
    decision_version = codec.document_hash(decision)
    operations.append(
        {
            "op_id": "op:record:heritage-decision",
            "kind": "record-decision",
            "logical_id": decision_id,
            "version_id": decision_version,
            "decision": decision,
        }
    )
    result_heads[decision_id] = decision_version

    expected_snapshot = {
        "schema": "evidence-snapshot/0.1",
        "project_id": project_id,
        "branch_id": branch_id,
        "revision": 1,
        "parent_snapshot_hashes": [initial_record.snapshot_hash],
        "object_heads": dict(sorted(result_heads.items())),
        "retired_logical_ids": [],
        "created_at": created_at,
        "security": deepcopy(SECURITY),
    }
    delta_id = f"delta:heritage:{dataset.id}:reconstruction-001"
    delta = {
        "schema": "evidence-delta/0.1",
        "delta_id": delta_id,
        "project_id": project_id,
        "branch_id": branch_id,
        "parents": [
            {
                "branch_id": branch_id,
                "revision": 0,
                "snapshot_hash": initial_record.snapshot_hash,
            }
        ],
        "new_revision": 1,
        "operations": operations,
        "affected_claim_ids": sorted(claim_ids),
        "source_artifact_digests": sorted(set(source_digests)),
        "producer": deepcopy(run),
        "verification_result_ids": [verification_id],
        "created_at": created_at,
        "result_snapshot_hash": codec.document_hash(expected_snapshot),
        "authorization": {
            "policy_ref": "heritageweave.synthetic-local/0.1",
            "outcome": "allow",
            "reason": "Local deterministic synthetic spike.",
        },
        "security": deepcopy(SECURITY),
        "signature": None,
    }
    receipt = store.commit(
        delta,
        expected_head=initial_record.snapshot_hash,
        client_request_id=f"request:heritage:{dataset.id}:reconstruction-001",
        actor_id=curator_id,
        tenant_id=tenant_id,
    )
    replayed_snapshot = store.replay(
        snapshot_hash=receipt.snapshot_hash,
        tenant_id=tenant_id,
    )
    replay_verified = replayed_snapshot == expected_snapshot
    if not replay_verified:
        raise RuntimeError("evidence replay did not reproduce the expected snapshot")

    summary = {
        "schema": "org.svend4.heritageweave/evidence-run-summary/0.1",
        "materialization_status": "in-memory-replay-only",
        "dataset_id": dataset.id,
        "project_id": project_id,
        "branch_id": branch_id,
        "initial_snapshot_hash": initial_record.snapshot_hash,
        "result_snapshot_hash": receipt.snapshot_hash,
        "delta_id": delta_id,
        "selected_hypothesis_id": selected_hypothesis_id,
        "retained_alternative_ids": hypothesis_ids[1:],
        "source_artifact_digests": sorted(set(source_digests)),
        "unavailable_channels": unavailable_channels,
        "object_ids": {
            "source_artifacts": artifact_ids,
            "fragment_observations": fragment_observation_ids,
            "interface_observations": interface_observation_ids,
            "claims": claim_ids,
            "evidence_links": link_ids,
            "confidence_statements": confidence_ids,
            "hypotheses": hypothesis_ids,
            "verifications": [verification_id],
            "decisions": [decision_id],
        },
        "counts": {
            "source_artifacts": len(artifact_ids),
            "fragment_observations": len(fragment_observation_ids),
            "interface_observations": len(interface_observation_ids),
            "claims": len(claim_ids),
            "evidence_links": len(link_ids),
            "confidence_statements": len(confidence_ids),
            "hypotheses": len(hypothesis_ids),
            "verifications": 1,
            "decisions": 1,
        },
        "replay_verified": True,
    }
    return {
        "initial_snapshot_hash": initial_record.snapshot_hash,
        "committed_snapshot_hash": receipt.snapshot_hash,
        "initial_snapshot": initial_snapshot,
        "delta": delta,
        "replayed_snapshot": replayed_snapshot,
        "run_summary": summary,
    }




__all__ = [
    "DEFAULT_CREATED_AT",
    "DEFAULT_CURATOR_ID",
    "adapt_reconstruction",
]
