# Evidence Contracts conformance v0.1

JSON Schema is necessary but not sufficient. A conforming implementation must
pass the following semantic cases.

## Required cases

| Case | Expected behavior |
|---|---|
| canonical-basic | Produce the exact canonical string and object hash |
| idempotent-replay | Applying the same delta_id twice leaves one event/state change |
| stale-base | Reject a parent revision or snapshot hash that is not a current branch head |
| delta-id-reuse | Reject the same delta_id when canonical content differs |
| missing-reference | Reject a link or operation whose required version is unavailable |
| result-hash | Reject replay when computed snapshot hash differs |
| verifier-unavailable | Preserve unavailable separately from fail/pass |
| confidence-calibration | Reject probability without a calibration record |
| security-propagation | Derived data cannot silently lower source classification |
| branch-conflict | Preserve both parent branches and an explicit conflict record |
| extension-roundtrip | Preserve unknown namespaced extensions byte-semantically |
| redaction-view | Redaction produces a projection/event, not rewritten source bytes |

## Reproducibility classes

- deterministic: identical input/config/environment yields identical output;
- seeded: identical inputs and recorded seed yield identical output;
- attested-nondeterministic: output bytes/digest are retained because exact
  recomputation is not promised.

## Suggested error taxonomy

- E_SCHEMA — structural schema failure;
- E_CANONICAL — duplicate key, forbidden numeric value or codec failure;
- E_HASH — declared digest mismatch;
- E_STALE_BASE — parent is not the expected branch head;
- E_DELTA_ID_REUSE — idempotency ID bound to different content;
- E_REFERENCE — missing or wrong referenced object version;
- E_CALIBRATION — probability lacks an applicable calibration statement;
- E_SECURITY_DOWNGRADE — derived classification is weaker without policy proof;
- E_REPLAY_RESULT — materialized snapshot hash differs;
- E_AUTHORIZATION — actor/action/context denied or abstained.

## Cross-language release gate

Before external extraction, Python and either Go or TypeScript must:

1. validate the same fixtures;
2. produce identical canonical hashes;
3. materialize the same replay snapshot;
4. return the same required error class for invalid semantic cases;
5. preserve namespaced extension objects.

Domain conformance suites add stronger rules and cannot weaken these cases.
