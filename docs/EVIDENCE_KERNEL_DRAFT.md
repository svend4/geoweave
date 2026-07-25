# Evidence Kernel — draft contract v0.1

Status: architectural draft. It is not yet a published package or a stable API.

This document defines the smallest evidence contract that can be tested by
GeoWeave and its incubator projects. The kernel records why a result exists;
it does not implement map geometry, OCR, CAD, legal interpretation, biomedical
analysis, supply-chain rules or generative worlds.

See the [project portfolio](PROJECT_PORTFOLIO.md),
[incubator catalogue](../incubator/README.md), and the
[Machine-readable v0.1 draft](../contracts/evidence/v0.1/README.md).

## 1. Design objective

Every domain product should be able to export a result together with:

- immutable source references and content hashes;
- observations selected from those sources;
- claims and relations created from observations;
- competing hypotheses and explicit assumptions;
- algorithm, version, parameters and deterministic seed;
- calibrated uncertainty and verifier outputs;
- human or machine decisions;
- a replayable, hash-checked history.

A rendered map, timeline, CAD model, report or graph is a projection. It cannot
silently become the canonical evidence state.

## 2. Kernel and domain boundary

The kernel owns only the envelope, identity, provenance, branching, verification
records and replay rules. Domain extensions own payload schemas and validators.

| Kernel owns | Domain project owns |
|---|---|
| Stable logical and immutable version IDs | Meaning of a map seam, causal edge, CAD operation or policy control |
| Canonical serialization and hashes | OCR, homography, ICP, constraint solving, statistical models |
| Source, observation, claim and evidence-link envelopes | Domain selectors, coordinate systems, units and ontologies |
| Alternative branches and decisions | Candidate generation and global optimization |
| EvidenceDelta and EvidenceBundle | Domain operation payloads and exporters |
| Verifier result format | What constitutes valid domain evidence |

There is no UniversalFragment or universal solver. A domain extension is
versioned independently and cannot weaken kernel invariants.

## 3. Minimal entities

### SourceArtifact

An immutable external input: scan, log segment, paper, dataset, model weights,
policy text or supply event file.

Required fields: artifact_id, digest algorithm/value, media_type, byte_size or
explicit unknown, immutable locator/reference, acquisition provenance and
access classification. A hash proves equality to known bytes; it does not prove
authorship, authenticity or truth.

### Observation

A bounded reading of a source. It references artifact_id and a domain selector
such as byte range, page/region, time interval, JSON pointer, specimen tile or
trace span. It stores extractor identity/version, original coordinate/time
context and payload hash.

### SubjectRef

A typed domain reference with namespace, type URI and stable logical ID. The
kernel compares identity and versions but does not interpret the domain object.

### Claim

A typed assertion with SubjectRef, predicate, object/value, temporal/context
scope, modality and claimant. A claim is not accepted merely because it exists.

### EvidenceLink

A directed relation from an Observation or Claim to a Claim. Polarity is one of
supports, contradicts, qualifies or derives-from. Domain extensions may add a
more precise relation but must map it to one kernel polarity.

### HypothesisBranch

A named set of claims, evidence links, assumptions and domain state. It has one
or more parent heads. Competing branches remain addressable after a preferred
branch is selected.

### VerificationResult

A verifier/version, exact input version IDs, status pass/fail/unavailable/error, measured
values with units, thresholds, warnings, deterministic seed and output hash.
Unavailable and execution error are both distinct from fail.

### ConfidenceStatement

A typed raw score, ordinal value, probability, likelihood ratio or interval. It
records calibration reference, applicability cohort, coverage and dependency
assumptions. Different confidence kinds cannot be averaged without a domain
adapter.

### Decision

An actor records accept, reject, defer, supersede or request-review for a target
version or branch. It contains rationale and policy references. A human decision
is not converted into a probability.

## 4. Identity and canonicalization

Two identities are required:

- logical_id is stable across revisions and is used by interfaces;
- version_id identifies immutable canonical content.

Changing canonical content creates a new version_id. Reusing a version_id with
different content is a hard conflict. SourceArtifact digest never changes.
Retirement or redaction creates an event; it does not rewrite history.

Version 0.1 may reuse GeoWeave canonical JSON inside one Python implementation.
Before cross-language publication it must define and test a canonicalization
profile compatible with RFC 8785 or an equally explicit alternative. Hashes
must include a domain separator, schema version and object type so identical
JSON in different contexts cannot collide semantically.

Critical measured values use an explicit unit and preferably a decimal string;
NaN and infinity are forbidden. Original timestamps and clock domains are kept,
while normalized time uses RFC 3339 UTC with a recorded uncertainty interval.

## 5. Proof-carrying EvidenceDelta

An EvidenceDelta is a semantic change with enough evidence to validate its base,
producer, effects and result. A minimal envelope is:

~~~json
{
  "schema": "evidence-delta/0.1",
  "delta_id": "delta:01...",
  "project_id": "project:example",
  "branch_id": "branch:main",
  "parents": [
    {"revision": 12, "snapshot_hash": "sha256:..."}
  ],
  "new_revision": 13,
  "operations": [
    {
      "op_id": "op:01...",
      "kind": "put-version",
      "logical_id": "claim:temperature-limit",
      "object_type": "claim",
      "schema": "example.claim/1.0",
      "value_hash": "sha256:...",
      "value": {}
    }
  ],
  "affected_claim_ids": ["claim:temperature-limit"],
  "source_artifact_digests": ["sha256:..."],
  "producer": {
    "actor_id": "actor:...",
    "algorithm": "example-extractor",
    "version": "1.4.2",
    "parameters_hash": "sha256:...",
    "environment_hash": "sha256:...",
    "reproducibility": "seeded",
    "seed": 1729
  },
  "verification_result_ids": ["verification:01..."],
  "created_at": "2026-07-24T12:00:00Z",
  "result_snapshot_hash": "sha256:...",
  "signature": null
}
~~~

Signature is optional in the base contract and mandatory only when a project
policy requires it. When present, it signs the canonical envelope hash and all
referenced hashes. Authorization is evaluated separately; a valid signature
does not grant permission.

A delta has no universal confidence field. Confidence belongs to a claim,
evidence link or domain hypothesis and includes its calibration metadata.

## 6. Core operations

Version 0.1 supports a deliberately small event vocabulary:

- put-version — add immutable object content and move a logical head;
- retire — mark a logical object inactive with reason and policy basis;
- relate — add a versioned evidence relation;
- unrelate — retire a relation without deleting its history;
- record-verification — attach a VerificationResult;
- record-decision — attach a Decision;
- merge-branch — create an explicit multi-parent head and conflict record.

A domain operation such as map move, CAD extrusion or policy exception is stored
as a versioned domain payload referenced by put-version. Kernel validation checks
the envelope and declared schema; the domain verifier checks its meaning.

## 7. Branches, snapshots and replay

The history is a DAG, not an unordered collection of last-write-wins changes.
The first implementation may allow only one parent per ordinary delta and an
explicit merge operation. A full CRDT is not required.

At merge time, each parent is validated against its own reachable-version
context. A pinned reference valid only in one branch cannot retroactively make
another parent valid, and the working version set is exactly the union of those
parent contexts.

Replay must:

1. verify parent revision and snapshot hash;
2. reject an already used delta_id with different content;
3. apply operations in canonical order;
4. validate object schemas and referential integrity;
5. execute required deterministic verifiers;
6. compare the computed result snapshot hash;
7. preserve losing branches and conflict witnesses.

Late clients receive a snapshot/keyframe plus known/missing delta IDs. Large
assets are transferred once by content hash; subsequent updates reference them.

## 8. Confidence and evidence quality

Every probabilistic value records:

- raw score and score semantics;
- calibration method/version and calibration dataset hash;
- calibrated probability when such an interpretation is justified;
- evidence channels used, missing or unavailable;
- validity scope and expiration/freshness when relevant.

Unavailable evidence is unknown, not zero, and reduces reported coverage.
Scores from unrelated channels are not averaged without a validated fusion
model. Rank is not probability. A hard constraint failure is never averaged
with a soft score; only an explicit policy override can proceed.
Human acceptance is a Decision. Validation reports include Brier score/ECE or a
domain-appropriate calibration measure whenever probability is claimed.

## 9. Language-neutral ports

Projects implement these ports without importing GeoWeave internals:

- Importer: external reference -> SourceArtifact and Observation versions;
- CandidateGenerator: observations/state -> candidate hypothesis versions;
- Scorer: candidate -> component evidence and calibrated output;
- Solver: candidate graph + constraints -> alternative branches;
- Verifier: exact input versions -> VerificationResult;
- Projector: snapshot/branch -> non-authoritative read model;
- Exporter: selected state -> domain export and EvidenceBundle;
- PolicyEvaluator: actor/action/context -> authorization decision;
- Explainer: target version -> minimal proof/provenance graph.

Every result identifies the implementation, version, parameters, environment
and deterministic seed. Network transport is outside the kernel; infon-style
ACK/gap-fill is one possible adapter.

## 10. EvidenceBundle

A portable bundle contains:

~~~text
manifest.json
schemas/
objects/*.json or objects.ndjson
deltas/*.json
verifications/*.json
signatures/
assets/ or immutable external asset references
projections/ (optional and non-authoritative)
~~~

The manifest lists every path, media type, digest, schema, access classification
and root snapshot hash. Selective disclosure is a later extension: version 0.1
must first produce a complete internally verifiable bundle.

## 11. Security and governance

- AI output is always a proposed Observation, Claim or relation with model and
  input provenance; it cannot silently mutate an accepted branch.
- Content hashes do not replace signatures, trusted timestamps or chain of
  custody.
- Redaction creates a policy-bound projection; originals and audit events remain
  separate subject to retention law.
- Secrets and personal identifiers do not enter general UI projections or test
  fixtures.
- Domain projects define threat models, authorization and required signatures.
- Security/access labels propagate to derived objects unless a stricter domain
  policy proves a safe projection.
- Untrusted payloads, generators and notebooks execute with explicit resource
  budgets in a sandbox.

## 12. Migration from current GeoWeave

| Current element | Kernel path |
|---|---|
| canonical_json/canonical_hash | Candidate reuse after cross-language canonicalization tests |
| MapDelta envelope | Adapt into EvidenceDelta; keep map operations as domain payloads |
| SceneStore/replay | Adapt into branch-aware EvidenceStore |
| MapSceneSpec | Remains a GeoWeave projection/domain snapshot |
| MapFragment/BoundarySignature | Remain cartographic; never move to kernel |
| MatchHypothesis | Inspires Claim/EvidenceLink but is not a base class |
| matching.py/assembly.py | Remain domain algorithms behind ports |
| web evidence/history panels | Potential shared UI only after a second real consumer |

No independent shared package has been extracted yet. An experimental semantic
reference now lives under `src/evidence_kernel_ref`; it is a design probe, not a
production dependency. Three different projects must still implement the same
fixtures independently: one geometric, one temporal/causal and one
claim/argument-oriented.

## 13. Conformance fixtures

Before publication, create machine-readable fixtures for:

- valid single-parent delta and idempotent replay;
- stale parent revision/hash rejection;
- reused delta_id with changed content rejection;
- missing referenced artifact rejection;
- unavailable/error verifier results distinct from failure;
- branch merge with an explicit conflict;
- missing evidence channel preserved as unavailable;
- cross-language canonical hash equality;
- bundle manifest tamper detection.

A conformance implementation must reproduce expected snapshot hashes exactly.
Domain fixtures are separate and may impose stronger rules.

## 14. Extraction gates

The kernel becomes a separate svend4/evidence-kernel repository only when:

1. At least three genuinely different consumers pass the same conformance suite
   without domain forks of the public contract.
2. JSON Schemas and migration rules have versioned compatibility tests.
3. Python and one independent Go/TypeScript implementation agree on hashes and
   replay results.
4. Branch/merge semantics, signature scope and error taxonomy are documented.
5. Package licensing and upstream attribution are unambiguous.
6. No public API mentions Map, CAD, Policy, Model or another domain noun.
7. A maintainer and release/security policy exist.

Until then this file is the contract draft, and GeoWeave remains the only
production-shaped implementation.
