# HeritageWeave domain model

This model is specific to planar documentary and cultural-heritage fragments.
It must not become a generic fragment model for maps, CAD, incidents or 3D
objects.

## Aggregate

### SourceLeaf

An immutable acquired raster or mask.

Required semantics:

- stable source ID;
- byte-level content hash;
- media type, byte size and immutable storage reference;
- pixel dimensions, resolution and colour profile when known;
- acquisition provenance, licence and security classification;
- derivation link when a normalized image or mask is produced from another
  artifact.

Changing bytes creates a new SourceLeaf. Metadata correction creates a new
version; it does not rewrite history.

### Fragment

A document fragment cut from or represented by one or more SourceLeaf objects.

It owns:

- a stable fragment ID;
- raster and binary-mask references;
- a local pixel coordinate system;
- dimensions and valid-pixel bounds;
- segmentation method, actor and history;
- derived interface IDs.

A Fragment is not `geoweave.MapFragment` and has no CRS.

### InterfaceSignature

An observed portion of the actual mask boundary that may join another
interface. It is not a cardinal rectangle side.

It contains:

- stable interface ID and fragment reference;
- ordered boundary samples in fragment-local coordinates;
- orientation and sampling convention;
- contour descriptors;
- a keypoint search band or region reference;
- the observation algorithm, version, parameters and source hashes.

Each interface may participate in at most one selected join in one
ReconstructionBranch.

### ChannelEvidence

Evidence for one join is kept in independent channels:

1. contour geometry;
2. image/keypoint continuity;
3. material/fibre or substrate;
4. ink/pigment;
5. text/reading order.

The target MVP channel result has one of `pass`, `fail`, `unavailable` or
`error`, plus its raw measurements, verification method and optional
calibrated probability. `unavailable` and `error` are not numeric zeroes.

The bounded S0 runtime deliberately implements a smaller observation state:
`available` or `unavailable`. Here `available` means only that a raw channel
measurement was computed; it does **not** mean that the join passed
verification. The evidence adapter records the raw measurements and emits one
separate aggregate `VerificationResult`. Per-channel `pass`, `fail` and
`error` results remain work for the real-data MVP.

MVP-0 implements the first two channels. The other three remain explicit
`unavailable` records.

“Independent channels” means independently named and auditable records, not a
claim of statistical independence. In the S0 baseline the contour score is
conditioned on the homography estimated from keypoint correspondences. A
future genuinely independent contour-only estimator would need its own
transform proposal and evaluation protocol.

### JoinHypothesis

A versioned proposal that two interfaces belong together.

It contains:

- source and target interface references;
- a 3×3 target-local-to-source-local or local-to-document homography with an
  explicit convention;
- correspondences, inlier mask or immutable correspondence artifact;
- residual summary and seam-distance evidence;
- independent ChannelEvidence records;
- a `rank_score`, or a calibrated probability with calibration-profile ID;
- matcher/estimator identity, version, parameters, seed and environment digest;
- compatibility and validation results;
- provenance and creation event.

Swapping endpoint serialization must not create a semantically duplicate
undirected join. Direction remains explicit for applying the homography.

### ReconstructionBranch

A compatible, versioned set of JoinHypothesis references and fragment
placements.

Invariants:

- a fragment occurs at most once;
- an interface is consumed by at most one selected join;
- every placement is reachable from the branch anchor;
- composed transforms around a cycle meet the declared tolerance;
- branch ranking is deterministic for equal inputs and environment;
- the top three are distinct by selected-join set;
- losing branches remain addressable.

### CuratorDecision

A human decision over a branch or join.

It records:

- stable decision ID;
- target object/version;
- `accept`, `reject`, `select` or `request-review`;
- actor, role, time and reason;
- source revision and resulting revision;
- policy or protocol version where applicable.

A decision never deletes a hypothesis and never mutates a SourceLeaf.

## Evidence-contract mapping

| HeritageWeave concept | Evidence contract concept |
|---|---|
| SourceLeaf raster or mask | `SourceArtifact` |
| Fragment segmentation and InterfaceSignature | `Observation` with a Heritage schema URI |
| ChannelEvidence | `VerificationResult` plus `ConfidenceStatement` when calibrated |
| JoinHypothesis | domain hypothesis object referenced by a `HypothesisBranch` |
| ReconstructionBranch | `HypothesisBranch` |
| CuratorDecision | `DecisionRecord` |
| join/support/derivation links | `EvidenceLink` |
| revision transition | `EvidenceDelta` |
| portable run | `EvidenceBundle` |

Domain payload schema references use a Heritage-owned namespace, for example:

~~~text
org.svend4.heritageweave/fragment/0.1
org.svend4.heritageweave/interface-signature/0.1
org.svend4.heritageweave/join-hypothesis/0.1
org.svend4.heritageweave/reconstruction-branch/0.1
~~~

Unknown namespaced extensions are preserved. A catch-all metadata object does
not replace typed Heritage domain payloads.

## Homography convention

Every matrix declaration includes:

- source coordinate-space ID;
- target coordinate-space ID;
- pixel-center convention;
- multiplication convention;
- units;
- normalization rule;
- degeneracy and finite-value checks.

For a column vector `p = [x, y, 1]^T`, the recommended MVP convention is:

~~~text
p_document ~ H_fragment_to_document · p_fragment
~~~

The projected result is divided by its third coordinate. A value whose third
coordinate is zero or non-finite is invalid.

## Confidence and ranking

Raw contour similarity, descriptor distance, inlier ratio, residual error and
text/material evidence are never averaged and called probability without an
evaluated calibration model.

Before calibration, branch selection uses a versioned `rank_score` policy. The
policy states:

- required channels;
- treatment of unavailable and error states;
- normalization fitted on which dataset;
- tie-breaking;
- compatibility penalties;
- calibration profile, if one exists.

## Ports

The domain and solver depend on local protocols, not concrete infrastructure:

~~~text
ArtifactReader
FeatureExtractor
PairwiseMatcher
BranchSolver
EvidencePort
PreviewWriter
Clock
IdFactory
~~~

Only an evidence adapter translates domain objects to public evidence-contract
JSON or, during Stage 0, invokes the experimental semantic reference. Details
are fixed in
[ADR/0001-contract-and-geoweave-boundary.md](ADR/0001-contract-and-geoweave-boundary.md).
