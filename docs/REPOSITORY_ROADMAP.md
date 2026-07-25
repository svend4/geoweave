# Repository and dependency roadmap

## Target dependency direction

~~~text
language-neutral evidence-contracts
                |
                v
          evidence-kernel
                |
                v
     domain adapter -> domain application
~~~

A product never imports another product as a library. PolicyWeave may consume a
signed ResearchWeave or ArgumentWeave EvidenceBundle, but it does not import
their source packages or internal database schemas.

## Stage 0 — incubator and contract draft

The current GeoWeave repository contains:

- working cartographic GeoWeave code;
- project charters and bounded spikes under incubator/;
- the Evidence Kernel draft;
- an experimental semantic reference under `src/evidence_kernel_ref` with
  executable conformance tests, kept internal until the extraction gates pass;
- an executable HeritageWeave synthetic vertical slice under
  `incubator/heritageweave/spike`, kept independent from GeoWeave domain code;
- draft language-neutral schemas, fixtures and conformance cases in
  [contracts/evidence/v0.1](../contracts/evidence/v0.1/README.md).

No production project depends on an incubator folder. No empty external
repository is created merely to reserve a name.

Four vertical slices should validate the model:

1. GeoWeave — spatial/geometric evidence;
2. HeritageWeave — document/image evidence;
3. IncidentWeave — temporal/causal evidence;
4. ArgumentWeave — claim/logic evidence.

## Stage 1 — contracts before runtime

The first shared external repository should be svend4/evidence-contracts, not a
runtime package. It will contain:

~~~text
schemas/
  artifact/
  observation/
  claim/
  relation/
  hypothesis/
  verification/
  confidence/
  provenance/
  evidence-delta/
  evidence-bundle/
fixtures/
  valid/
  invalid/
  canonical-json/
  hashes/
  replay/
  idempotency/
  stale-base/
  branching/
  merge-conflicts/
  redaction/
  signatures/
  forward-compatibility/
  domains/
conformance/
~~~

Golden tests require equal hashes across languages, idempotent delta replay,
stale-base rejection, result-hash equality, distinction of source/observation/
claim/hypothesis and explicit unavailable/error verification states.

Only after three different domains pass the same fixtures should
svend4/evidence-kernel be extracted. The kernel implements clean state,
branching, delta/replay, provenance and invariant checks, but no storage product,
network transport, UI, OCR, geometry or AI model.

## Stage 2 — first independent products

Recommended extraction order:

1. svend4/heritageweave
2. svend4/incidentweave
3. svend4/argumentweave
4. svend4/researchweave
5. svend4/systemweave

The first three provide the evidence needed to publish an evidence-kernel 0.x
candidate. ResearchWeave then stresses reproducibility and external artifacts;
SystemWeave stresses large versioned graphs.

## Stage 3 — specialized engines

6. svend4/knowledgeweave
7. svend4/modelweave
8. svend4/artifactweave
9. svend4/twinweave
10. svend4/cadweave

Possible shared specialist libraries are delayed until two real consumers exist:

| Candidate library | Consumers | Must not contain |
|---|---|---|
| weave-vision2d | HeritageWeave, BioWeave | evidence policy or domain ontology |
| weave-geometry3d | ArtifactWeave, TwinWeave | CAD B-Rep or map CRS policy |
| weave-temporal | IncidentWeave, PolicyWeave | legal conclusions or causality defaults |
| weave-sync | CADWeave, SupplyWeave | domain operations or authorization policy |
| weave-trust | EvidenceWeave, SupplyWeave | jurisdiction-specific admissibility rules |

## Stage 4 — high-trust projects

11. svend4/supplyweave
12. svend4/evidenceweave
13. svend4/policyweave
14. svend4/bioweave
15. svend4/worldweave as an independent Labs project

SupplyWeave, EvidenceWeave, PolicyWeave and BioWeave require their own threat
models, data policies and independent domain review. WorldWeave remains last so
experimental generators never determine production evidence requirements.

## Role of the five added projects

- ResearchWeave connects publications, protocols, data, code and replications.
- ArgumentWeave tests explicit support/attack/assumption semantics earliest.
- ModelWeave adds model/dataset/eval lineage and behavior deltas.
- SupplyWeave tests cross-organization trust, gap-fill and selective disclosure.
- PolicyWeave tests effective dates, interpretations, control mapping and
  evidence freshness.

ResearchWeave -> EvidenceBundle -> PolicyWeave and ArgumentWeave ->
EvidenceBundle -> PolicyWeave are data flows, not package dependencies.
ModelWeave may provide extractors and eval evidence but is never a source of
truth by itself.

## Repository template after extraction

~~~text
README.md
CHARTER.md
SECURITY.md
CONTRIBUTING.md
CHANGELOG.md
weave-project.yaml
docs/
  DOMAIN_BOUNDARY.md
  DOMAIN_MODEL.md
  THREAT_MODEL.md
  ADR/
  EXTRACTION_HISTORY.md
src/
  domain/
  application/
  ports/
  adapters/evidence_kernel/
schemas/extensions/
fixtures/synthetic/
tests/unit/
tests/contract/
tests/integration/
benchmarks/
examples/
~~~

weave-project.yaml records incubator origin, status, compatible contract range,
extension schemas, risk/data classes and external repository URL.

## Versioning

- Contracts remain 0.x until three independent consumers agree.
- Version 1.0 requires deterministic replay of older bundles and migrations from
  at least two preceding minor versions.
- Major means incompatible semantics or schema.
- Minor adds optional fields, operations or types.
- Patch changes docs/fixtures or fixes behavior without changing valid output.
- Every bundle stores contract_version.
- Every algorithmic result separately stores algorithm ID/version, parameters,
  environment digest and reproducibility class.
- Migrations are explicit deterministic commands; reading a bundle never
  performs a hidden migration.

## Anti-coupling rules

- No path dependencies, git submodules or copied kernel code.
- Kernel never imports a domain package.
- Every project owns its storage and migrations; there is no shared database.
- There are no cross-project distributed transactions.
- Inter-project exchange uses bundles/events and public schemas.
- Domain extensions use a namespace and schema URI; catch-all metadata does not
  replace a typed model.
- Kernel has no ORM, HTTP client, UI framework, OpenCV/GIS/CAD/ML dependency.
- Downstream owns the adapter that imports an upstream bundle.
- Confidence from different domains is not compared without a shared calibration
  profile and use-case policy.
- AI output is an Observation/Hypothesis proposal, never an accepted fact.
- A shared specialist package requires two consumers and stable conformance
  fixtures; evidence-kernel itself requires three diverse consumers.

The goal is a family of autonomous products compatible through a verifiable
evidence protocol, not fifteen forks of GeoWeave.
