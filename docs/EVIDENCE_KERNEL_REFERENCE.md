# Experimental Evidence Kernel semantic reference

## Purpose

`src/evidence_kernel_ref` is an executable experiment for the shared idea behind
GeoWeave and the future Weave projects: a **versioned evidence map** in which
every connection has immutable inputs, provenance, confidence or verification,
alternative branches, and replayable history.

It is deliberately domain-neutral. A map seam, manuscript fragment, incident
event, model evaluation, supply-chain lot, or policy interpretation is carried
as a versioned domain payload. The kernel hashes and preserves that payload but
does not decide what it means.

This code is a semantic reference and design probe. It is not yet the extracted
`evidence-kernel` package and must not be treated as a production trust
boundary.

## Implemented modules

| Module | Responsibility |
|---|---|
| `codec.py` | UTF-8-only JSON input, RFC 8785-oriented canonical encoding, UTF-16 property ordering, binary64 number rules, domain-separated SHA-256 |
| `verifier.py` | Pure delta materialization, immutable versions, reference and pinned-version checks, active-graph validation, security propagation, conservative merge checks |
| `store.py` | Single-process atomic CAS commit, request/delta idempotency, tenant-scoped audit indexes, forks, branch heads, deterministic DAG replay |
| `errors.py` | Stable machine-readable error classes |

The implementation accepts namespaced domain schemas through `put-version`.
Known kernel schemas receive stronger identity and reference checks; an unknown
domain payload remains opaque and must be validated by its domain adapter.

## Key invariants

- A `version_id` is the digest of canonical immutable content.
- A `delta_id` is bound to one unsigned delta fingerprint.
- A client request ID cannot be reused with different content or commit context.
- The current target-branch head must be a declared parent of its next delta.
- CAS is checked before and after pure verification.
- Failed verification does not publish versions, revisions, or branch history.
- A clean multi-parent merge is independent of parent order.
- Every merge parent is validated against its own reachable-version context;
  one parent cannot borrow an object that exists only in another branch, and
  the working version set must equal the exact union of all parent contexts.
- Conflicted merges fail closed; there is no implicit last-write-wins.
- Active logical references resolve to a compatible object schema.
- Optional `ObjectRef.version_id` resolves the exact reachable historical version.
- A `SourceArtifact` logical identity cannot change its source `content_hash`.
- A logical ID cannot change its schema family, including after retirement.
- Snapshot security cannot be weaker than any active object, and a derived
  object cannot be weaker than its referenced inputs.
- Declared affected claims, verification results, and source digests are checked
  against operations and reachable evidence.
- A precomputed authorization outcome other than `allow` is rejected.
- Replay re-hashes snapshots, reachable objects, stored delta bytes, delta
  fingerprints, forks, and result snapshots.
- Revisions, deltas, idempotency receipts, and version access are tenant-scoped.

## Minimal use

~~~python
from evidence_kernel_ref import CanonicalCodec, EvidenceStore

codec = CanonicalCodec()
store = EvidenceStore(codec=codec)

genesis = store.register_initial(snapshot, objects=[source, observation])
receipt = store.commit(
    delta,
    expected_head=genesis.snapshot_hash,
    client_request_id="request:ingest-001",
    actor_id="actor:curator",
)

verified_snapshot = store.replay(snapshot_hash=receipt.snapshot_hash)
~~~

The runnable examples for the current contract are the fixtures in
`contracts/evidence/v0.1/fixtures`, exercised by
`tests/test_evidence_kernel_ref.py`.

## What GeoWeave can reuse

GeoWeave should keep geometry, CRS, boundary signatures, feature matching, and
assembly optimization in its domain layer. Its adapter can map:

| GeoWeave concept | Evidence contract |
|---|---|
| input map or scan | `SourceArtifact` |
| selected edge/keypoint/region | `Observation` |
| proposed adjacency or placement | `Claim` |
| support/contradiction between observations and placements | `EvidenceLink` |
| alternative reconstruction | branch plus `HypothesisBranch` |
| accepted reconstruction | `DecisionRecord` |
| map edit or optimizer result | domain payload referenced by `put-version` |
| collaborative update | `EvidenceDelta` |

The same kernel mechanics can then support ResearchWeave, ArgumentWeave,
ModelWeave, SupplyWeave, and PolicyWeave without moving their ontologies or
algorithms into GeoWeave.

## Explicit limitations

### Structural validation

The code performs canonical, envelope, and semantic checks, but it is **not a
complete Draft 2020-12 JSON Schema validator**. Untrusted documents must first
be validated against `contracts/evidence/v0.1/schemas` by a conforming validator.
Format checks, every `additionalProperties` rule, and every schema conditional
are not reproduced manually in this package.

### Merge conflicts

Conflict-free merge is implemented. If parents contain different versions of
one logical ID, the current prototype requires an explicit same-delta
replacement version and otherwise rejects the merge without changing either
branch. `retire` and `unrelate` are not conflict-resolution operations in this
prototype.

The draft's richer model—committing a first-class conflict record while keeping
an unresolved merged head—is deferred. The current merge fixture is descriptive,
not a full replay case, because it does not include its alternative parent
snapshot and expected merged snapshot. The `conflict:*` versus logical-ID
convention also needs one contract decision.

### Trust and durability

Not implemented:

- cryptographic signature verification, key rotation, or revocation;
- authorization policy execution, RBAC/ABAC, or redaction (an `allow` value is
  accepted as an assertion, not independently proved by this prototype);
- a durable database, process-safe locking, distributed consensus, or network
  synchronization;
- CRDT merge or automatic semantic conflict resolution;
- out-of-order buffering, compaction, garbage collection, or migrations;
- encrypted or selectively disclosed bundles;
- a certified cross-language implementation of every RFC 8785 number vector.

Branch IDs are tenant-wide in this in-memory store. A production adapter should
scope them by project or use globally unique branch identifiers.

## Extraction gates

Before creating an independent repository:

1. Add full JSON Schema validation at the untrusted-input boundary.
2. Decide and fixture the unresolved-conflict representation.
3. Run the same canonical/replay fixtures in Python and Go or TypeScript.
4. Build adapters for at least three different domains.
5. Replace the in-memory store with a durable transactional adapter.
6. Define signature, authorization, redaction, migration, and threat models.

