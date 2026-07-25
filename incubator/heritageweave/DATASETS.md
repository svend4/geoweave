# HeritageWeave dataset register

No real dataset has been approved yet. A public URL, apparent availability or
museum ownership does not by itself grant permission to redistribute images,
masks, annotations or derived fragments.

## Dataset roles

### S0 — deterministic synthetic fixture

- ID: `heritageweave-synthetic-grid-4x3-v1`
- Purpose: pipeline, invariant, replay and metric tests.
- Shape: 4 columns × 3 rows, 12 fragments, 17 true seams.
- Ground truth: generator-defined placements and adjacency.
- Status: blueprint; raster and mask materializer is not implemented.
- Accuracy claim: none. S0 cannot satisfy a real-data or extraction gate.
- Licence status: follows the future repository/code licence decision; do not
  redistribute generated assets until that decision is explicit.

See [fixtures/synthetic/README.md](fixtures/synthetic/README.md).

### R1 — first real MVP dataset

Status: not selected.

Required properties:

- 10–30 planar document fragments;
- explicit right to process and, if fixtures are committed, redistribute;
- masks or permission to publish derived masks;
- known adjacency/placement ground truth or a signed expert-review protocol;
- sufficient resolution for held-out contour and keypoint evaluation;
- provenance and acquisition metadata;
- no overlap with calibration/training data used to tune ranking thresholds.

R1 is the MVP-0 real-data gate.

### R2 — independent transfer dataset

Status: not selected.

R2 must differ materially from R1 in institution/source, document type or
damage/acquisition characteristics. It must not be another crop of the same
parent image. R2 is required before repository extraction.

## Dataset record template

Every candidate receives a record containing:

~~~text
dataset_id:
title:
holding_institution:
canonical_source_url:
accessed_at:
document_type:
fragment_count:
image_media_types:
resolution:
colour_profile:
ground_truth_kind:
ground_truth_author:
ground_truth_protocol:
licence_spdx_or_rights_uri:
redistribution_allowed:
derived_masks_allowed:
commercial_use_allowed:
attribution_text:
personal_or_sensitive_data:
security_classification:
known_biases:
known_damage:
selection_reason:
exclusions:
immutable_manifest_hash:
ground_truth_hash:
reviewer:
reviewed_at:
status:
~~~

`status` is one of `candidate`, `rights-review`, `approved-local`,
`approved-redistributable` or `rejected`.

## Ground-truth protocol

Preferred ground truth contains:

- the unordered true adjacency set;
- interface-level endpoints for every seam;
- fragment-to-document transforms or independent control points;
- ambiguous and unknowable seams explicitly marked;
- annotator identity or pseudonymous reviewer ID;
- protocol/version and disagreement resolution;
- immutable annotation hash.

Ambiguous seams are reported separately and are not silently counted as
negative. Evaluation publishes both strict results and results under the
declared ambiguity policy.

## Leakage controls

- Matcher thresholds and calibration are fitted on neither R2 nor its ground
  truth.
- Correspondences used to fit a homography are excluded from reprojection
  evaluation.
- A synthetic base image derived from a real evaluation image is part of that
  real dataset, not an independent synthetic set.
- Curator feedback used to change a model creates a new evaluation round and
  cannot be reported as untouched hold-out performance.
- Ground-truth files are never packaged as reconstruction input.

## Rights and data handling

- Store immutable originals separately from generated fragments and previews.
- Record the licence/rights statement as observed at acquisition time.
- Do not infer a licence from missing metadata.
- Do not commit restricted assets; commit a manifest and acquisition
  instructions only when the rights permit that.
- Derived masks, thumbnails and feature descriptors may remain restricted even
  when source viewing is public.
- A takedown must retire distribution references without rewriting historical
  evidence records.

## Promotion gates

| Promotion | Dataset requirement |
|---|---|
| Implement synthetic CI | S0 materializer and hashes complete |
| Declare MVP-0 | S0 passes and R1 passes Gate B |
| Extract repository | R1 and independent R2 each pass Gate B |
| Publish calibrated probability | combined R1/R2 calibration passes Gate C |

Metric definitions and thresholds are in [ACCEPTANCE.md](ACCEPTANCE.md).
