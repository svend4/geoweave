# Evidence Contracts v0.1

Status: draft contract fixtures. These files are not yet a released package.

This directory is the language-neutral boundary proposed for GeoWeave and the
incubator projects. It contains JSON Schema Draft 2020-12 envelopes, canonical
hash rules and golden conformance cases. It deliberately contains no Python
models, storage implementation, network transport or domain algorithm.

## Layout

~~~text
schemas/                 JSON Schema envelopes and shared definitions
fixtures/valid/           examples that must validate
fixtures/invalid/         examples that must be rejected
fixtures/canonical-json/  canonical bytes and expected hashes
fixtures/replay/          initial state, deltas and expected result
conformance/              semantic rules beyond JSON Schema
~~~

## Contract boundary

Schema validation proves only structural validity. A conforming implementation
must additionally check hashes, references, authorization, branch parents,
idempotency, calibration rules and deterministic replay.

Domain payloads declare their own schema reference. The contracts package does
not interpret OCR, map geometry, causality, CAD, biology, supply lots, model
evals or legal controls.

## Compatibility policy

- 0.1 is experimental and may change after vertical-slice feedback.
- Additive domain data goes under a namespaced extensions object.
- Unknown extension keys are preserved during read/write/replay.
- Existing canonical content is immutable; correction creates a new version.
- A reader never performs a hidden migration.
- Contract 1.0 requires three independent consumers and cross-language replay.

## Validation layers

1. Parse JSON while rejecting duplicate object keys.
2. Validate the referenced Draft 2020-12 schema.
3. Apply canonicalization and verify all declared hashes.
4. Apply semantic conformance rules.
5. Replay the delta and compare result_snapshot_hash.
6. Evaluate domain validators and authorization policy.

See [canonicalization](CANONICALIZATION.md),
[conformance cases](conformance/README.md), and the
[evidence-kernel draft](../../../docs/EVIDENCE_KERNEL_DRAFT.md).

## Repository-local checks

The standard-library structural and golden-hash checks live in
[tests/test_evidence_contracts.py](../../../tests/test_evidence_contracts.py).
A full conformance implementation must additionally use a Draft 2020-12 schema
validator and execute every expected semantic error in fixtures/manifest.json.
