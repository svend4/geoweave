# HeritageWeave bounded spike

The domain runtime in this directory is the executable MVP-0 baseline described
in [`../MVP.md`](../MVP.md). It does not import `geoweave` and does not contain
GIS, CRS, GeoJSON, OCR, segmentation, or restoration-generation code.

The repository demo is not yet a standalone installed package: only
`heritageweave.evidence_adapter` imports the repository-local experimental
`evidence_kernel_ref`. Consequently the demo is run from the repository root
with both source directories on `PYTHONPATH`; extraction waits for a published
kernel package.

It reconstructs a pinned 4×3 synthetic document fixture:

- 12 immutable fragment observations;
- separately recorded contour and keypoint measurements (the contour score is
  conditioned on the keypoint-derived homography);
- explicit unavailable material, ink, and text channels;
- deterministic DLT/RANSAC homographies and mutual top-k pruning;
- bounded beam search with three retained reconstruction branches;
- an Evidence Contracts D0/D1 projection, curator decision, and replay.

From the repository root:

~~~powershell
$env:PYTHONPATH='incubator/heritageweave/spike/src;src'
python -m heritageweave demo
~~~

To write the compact report:

~~~powershell
python -m heritageweave demo --output .\heritage-run
~~~

The output is a report over an in-memory evidence run, not yet a portable
filesystem `EvidenceBundle`. Bundle packaging, real PNG/TIFF ingestion, masks,
and curator decision commands remain explicit next steps.

These tests verify the bounded vertical slice, not every Gate A requirement.
There are no materialized raster/mask bytes yet, so byte-level immutability
cannot be claimed; the current check only proves that frozen in-memory source
observations are unchanged.

Tests:

~~~powershell
python -m unittest discover -s incubator/heritageweave/spike/tests -v
~~~