# HeritageWeave MVP-0

Status: bounded Stage-0 spike  
Scope owner: not assigned  
Runtime status: synthetic vertical slice implemented; real-data MVP not reached

## Implemented Stage-0 slice

The executable package in [spike/](spike/README.md) implements the narrow S0
path over 12 deterministic in-memory fragments: contour and keypoint
observations, DLT/RANSAC homographies, mutual top-k, bounded top-3 beam search,
evidence-contract projection, a curator selection and exact delta replay.

The two computed channels are separately attributable, but not statistically
independent in this baseline: contour agreement is measured after applying the
homography estimated from keypoints. Runtime channel status is currently
`available`/`unavailable`; per-channel verification outcomes
`pass`/`fail`/`error` belong to the later real-data MVP.

It does not yet materialize PNG/TIFF files and masks, ingest a real manifest,
write previews or package a portable filesystem `EvidenceBundle`. Therefore
the project status is `prototype`, not a completed MVP-0 or an extractable
repository.

## Outcome

Given 10–30 pre-segmented raster fragments of one planar document,
HeritageWeave MVP-0 produces three auditable reconstruction branches, records a
curator decision and verifies exact replay without modifying a source image.

The source scan is evidence. A reconstruction is a versioned hypothesis, never
a replacement for that source.

## Primary user and scenario

The primary user is an archive curator or conservator reviewing a proposed
assembly of a manuscript, drawing, archival sheet, fresco photograph or mosaic.

The single MVP-0 flow is:

1. validate a local manifest, raster files and binary masks;
2. hash immutable inputs and record their provenance;
3. derive an actual interface contour for every fragment;
4. propose pairwise joins using contour geometry and image keypoints;
5. estimate a homography and residual evidence for every retained join;
6. prune candidates with mutual top-k;
7. compare a deterministic greedy baseline with bounded beam search;
8. preserve the three highest-ranked compatible reconstruction branches;
9. let a curator select or reject a branch or an individual join;
10. export a preview and an EvidenceBundle, then verify deterministic replay.

## In scope

- One planar 2D document per run.
- 10–30 local PNG or TIFF fragments.
- A supplied binary mask for every fragment; automatic segmentation is not
  part of MVP-0.
- Pixel-local document coordinates. There is no map CRS.
- Immutable source and mask hashes.
- Stable fragment, interface, join, branch and decision identifiers.
- Actual mask-derived contours instead of cardinal rectangle labels.
- Two implemented evidence channels:
  - contour geometry;
  - image keypoints and correspondences.
- A 3×3 local-to-document homography with inlier count and residual summary.
- Explicit `unavailable` results for material/fibre, ink/pigment and
  text/reading-order channels.
- Mutual top-k candidate pruning.
- A deterministic greedy baseline.
- A bounded beam search retaining three distinct compatible branches.
- Preservation of rejected joins and losing branches.
- A curator decision with actor, time, action, target, reason and provenance.
- JSON evidence, an SVG or PNG preview and a contract-compatible
  EvidenceBundle.
- Exact replay of a stored bundle to the declared snapshot hash.

## Target CLI contract beyond the current demo

The later real-data MVP should expose these four workflows:

~~~text
heritageweave validate MANIFEST
heritageweave reconstruct MANIFEST --output RUN
heritageweave decide RUN --branch BRANCH_ID --action accept
heritageweave verify RUN
~~~

`reconstruct` proposes evidence; it never silently accepts a reconstruction.
`decide` creates a new revision and does not mutate or delete earlier evidence.

## Required output

A successful run contains:

~~~text
run/
  manifest.json
  objects/
    source-artifacts/
    observations/
    join-hypotheses/
    reconstruction-branches/
    decisions/
    verifications/
  previews/
    branches.svg
    selected.png
  evidence-bundle-manifest.json
  metrics.json
~~~

Generated timestamps belong to event records. Candidate identity and
algorithmic output must not depend on wall-clock time.

## Explicit non-goals

- Remote IIIF ingestion and publication.
- ALTO import, OCR and reading-order inference.
- Automatic fragment segmentation.
- Fibre, paper, pigment or ink classifiers.
- Non-rigid paper deformation and colour restoration.
- Generative inpainting of missing content.
- Counterfactual or confidence-heatmap web UI.
- HTTP API, database product or multi-user collaboration.
- Gap-fill, late join and distributed synchronization.
- Signatures, RBAC/ABAC and production authorization policy.
- 3D reconstruction, GIS, GeoJSON and map CRS handling.
- Extraction of a shared `weave-vision2d` library.

These can be proposed only after MVP-0 meets the real-dataset gates in
[ACCEPTANCE.md](ACCEPTANCE.md).

## Definition of done

MVP-0 is complete only when:

- the synthetic 4×3 fixture passes every CI gate;
- one licensed real dataset with 10–30 fragments passes the MVP gate;
- every join is traceable to immutable inputs and algorithm metadata;
- missing evidence channels remain explicitly unavailable;
- curator decisions create revisions and preserve alternatives;
- replay produces the declared snapshot hash;
- domain code contains no import from `geoweave`;
- the current limitations and failed metrics are published with the result.

Passing MVP-0 is not permission to extract a repository. Repository extraction
also requires the two-dataset and organizational gates in
[ACCEPTANCE.md](ACCEPTANCE.md) and [DATASETS.md](DATASETS.md).
