# Synthetic 4×3 fixture blueprint

This directory defines the deterministic S0 fixture for HeritageWeave MVP-0.
It is a generator blueprint, not a checked-in raster dataset and not evidence
of accuracy on historical material.

## Fixed topology

- Dataset ID: `heritageweave-synthetic-grid-4x3-v1`
- Grid: 4 columns × 3 rows
- Fragment count: 12
- True horizontal seams: 9
- True vertical seams: 8
- Total true seams: 17

Fragment IDs use `fragment:r{row}c{column}` with one-based indices. Interface
IDs use opaque fragment-local suffixes `i01`–`i04`, assigned by deterministic
contour traversal. The ID does not encode a cardinal side or neighbour.

## Generator metadata

The blueprint in [manifest.json](manifest.json) fixes:

- generator ID and semantic version;
- seed `20260724`;
- a 1600×1200 procedural source canvas;
- 400×400 logical cells;
- a 32-pixel observation context around each cell;
- output size 464×464 with deterministic padding at the outer border;
- deterministic paper texture, line/text-like marks, stains and contour jitter;
- PNG raster and 8-bit binary PNG mask output;
- fixed fragment and ground-truth IDs.

The observation context exists to exercise the keypoint/homography pipeline.
It is a synthetic test convenience and is not a claim that real torn fragments
have overlapping visual content.

## Materialization contract

The future generator writes:

~~~text
generated/
  source/document.png
  fragments/fragment-r1c1.png
  ...
  fragments/fragment-r3c4.png
  masks/fragment-r1c1-mask.png
  ...
  masks/fragment-r3c4-mask.png
  ingest-manifest.json
~~~

`ingest-manifest.json` is distinct from the checked-in generator blueprint. It
must contain the byte-level `sha256:` content hash and byte size of every
generated source, fragment and mask. The blueprint deliberately does not invent
hashes for files that do not yet exist.

Materialization is accepted only when:

- two runs in the pinned environment produce identical bytes and hashes;
- every mask is binary and dimensionally equal to its fragment;
- exactly 12 fragment/mask pairs exist;
- [ground-truth.json](ground-truth.json) contains exactly 12 placements and
  17 unique seams;
- no ground-truth field is copied into matcher input.

## Coordinate convention

The procedural document uses pixel-center coordinates and column vectors:

~~~text
p_document ~ H_fragment_to_document · p_fragment
~~~

All blueprint placements are translations represented as valid 3×3
homographies. Translation is sufficient for the first deterministic invariant
fixture; later synthetic perturbation fixtures may add perspective warp without
changing S0.

## What S0 proves

- stable IDs and deterministic generation;
- hash and manifest validation;
- contour/interface extraction;
- candidate and branch invariants;
- correct metric implementation;
- evidence-contract projection, delta commit and replay;
- preservation of alternatives and curator decisions.

It does not prove robustness to handwriting, ageing, tears, missing material,
scanner variation, non-rigid deformation or real-world image ambiguity.
The current in-memory materializer also does not produce the PNG/mask tree or
a portable filesystem `EvidenceBundle`.
