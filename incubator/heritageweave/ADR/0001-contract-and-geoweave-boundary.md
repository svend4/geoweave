# ADR 0001: Evidence-contract and GeoWeave boundary

- Status: accepted for the bounded spike
- Date: 2026-07-24
- Decision owners: portfolio architecture; HeritageWeave owner pending

## Context

HeritageWeave originates from patterns explored by GeoWeave, `meta2` and
`infon`, but it has a different source of truth, coordinate model, validation
protocol and product user.

Direct reuse of GeoWeave runtime classes would make a document fragment look
like a map tile:

- `MapFragment` requires map-oriented assumptions;
- `BoundarySignature` models cardinal sides rather than physical contours;
- `MapSceneSpec`, `Feature`, GeoJSON and CRS are cartographic read models;
- GeoWeave assembly currently represents a grid-like similarity placement;
- the GeoWeave CLI emits map scene, assembly and history files rather than a
  Heritage EvidenceBundle.

The evidence contract is intentionally language- and domain-neutral, while the
experimental Python semantic reference is not yet a published dependency.

## Decision

HeritageWeave is an autonomous domain spike under `incubator/heritageweave`.
It owns its domain model, vision pipeline, storage decisions, CLI, schemas and
tests.

The dependency direction is:

~~~text
Heritage domain/application
          |
          v
    local EvidencePort
          |
          v
 Heritage evidence adapter
          |
          v
public evidence JSON contracts
~~~

During Stage 0, a test or composition-root adapter may call the experimental
`evidence_kernel_ref` semantic reference. That dependency:

- is confined to the adapter/composition root;
- is not visible in Heritage domain types;
- is not a path, package or runtime dependency of an extracted repository;
- is replaceable by a conforming published implementation;
- does not allow importing GeoWeave modules.

## Allowed reuse

- Public evidence JSON schemas, fixture semantics and canonicalization rules.
- Stable-ID, immutable-artifact, provenance, alternative and replay concepts.
- The algorithmic pattern of deterministic candidate sorting and mutual top-k.
- The algorithmic pattern of greedy and beam baselines.
- Independently implemented keypoint, DLT/RANSAC and homography mathematics
  after licence review.
- UI interaction ideas such as comparing alternatives.

Allowed reuse is a contract or pattern unless a source file's licence and
domain suitability have both been verified.

## Forbidden coupling

Heritage runtime and public schemas must not:

- import `geoweave` or any `geoweave.*` module;
- import `MapFragment`, `BoundarySignature`, `MapSceneSpec`, `Feature`,
  `SceneStore` or GeoWeave `MapDelta`;
- expose CRS or GeoJSON as required Heritage concepts;
- call the `geoweave` CLI, API or web viewer;
- share GeoWeave storage tables or migrations;
- use a git submodule, parent-repository path dependency or copied kernel code;
- write into GeoWeave output directories;
- compare GeoWeave and Heritage confidence values without a shared calibration
  profile and explicit use-case policy.

No product imports another product as a library.

## Evidence adapter responsibilities

The adapter:

- maps SourceLeaf to `SourceArtifact`;
- maps derived fragment/interface data to typed `Observation` payloads;
- maps join and branch records to hypothesis objects and `HypothesisBranch`;
- maps curator actions to `DecisionRecord`;
- creates `EvidenceDelta` objects and, after the packaging gate, portable
  EvidenceBundle objects;
- preserves unknown namespaced extensions;
- verifies hashes, references, security propagation and replay through a
  conforming implementation.

It does not:

- extract keypoints;
- rank joins;
- solve reconstruction branches;
- interpret curator policy;
- turn a failed or unavailable channel into a domain decision.

The current S0 adapter stops at an in-memory evidence snapshot, delta, decision
and verified replay. Filesystem EvidenceBundle packaging is deliberately not
claimed by the prototype.

## Enforcement

The future spike CI must include:

1. an AST import test rejecting `geoweave` in all Heritage Python modules;
2. a schema vocabulary test rejecting map-only type names and required CRS;
3. evidence-contract fixture and replay conformance tests;
4. a packaging test proving the nested spike has no parent path dependency;
5. a search for copied GeoWeave copyright/source headers or duplicated files.

A simple text search is useful as a smoke check but does not replace the AST
test:

~~~text
rg -n "from geoweave|import geoweave" incubator/heritageweave/spike
~~~

The expected result is empty.

## Consequences

Positive:

- document semantics remain explicit;
- extraction can retain the incubator folder history;
- the evidence contract is tested by a genuinely different domain;
- GeoWeave can evolve without breaking Heritage code.

Costs:

- some small adapter and baseline code is written independently;
- the Stage-0 experimental adapter is temporary;
- cross-product UI and vision libraries are delayed.

This delay is intentional. `weave-vision2d` can be proposed only after a second
real consumer, such as BioWeave, confirms stable interfaces and fixtures.
