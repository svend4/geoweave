# GeoWeave — Evidence Atlas

GeoWeave is a working MVP for assembling map fragments into a **versioned map
of evidence**. Every proposed seam keeps its source boundaries, component
scores, confidence, alternatives, and revision history.

The project combines two architectural ideas:

- fragment matching and global assembly inspired by `meta2`;
- semantic snapshots, compact deltas, replay, and local rendering inspired by
  `infon`.

GeoWeave does not copy either repository's data model. It uses stable composite
boundary IDs, explicit CRS metadata, feature IDs, optimistic revisions, and
canonical hashes.

## What the MVP demonstrates

- deterministic synthetic map fragments with known ground truth;
- explainable boundary matching with top-k candidate pruning;
- placement of a connected fragment graph;
- accepted seams and rejected alternatives;
- GeoJSON-compatible map features;
- confidence and provenance attached to every seam;
- `MapSceneSpec` snapshots;
- idempotent, hash-checked `MapDelta` application and replay;
- a local HTTP API and an SVG evidence-map viewer.

## Run

Python 3.11 or newer is required.

```powershell
python -m pip install -e .
geoweave demo --output examples/demo-output
geoweave serve --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000`.

The package can also be run without installation:

```powershell
$env:PYTHONPATH = "src"
python -m geoweave demo
python -m geoweave serve
```

## Tests

The core test suite uses the Python standard library:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

## Scope

This is an engineering proof of concept, not a production GIS or a claim of
state-of-the-art reconstruction accuracy. The demo operates on vector-like
boundary profiles. Real scanned maps additionally need image keypoints,
RANSAC/homography, reprojection, topology validation, and ground-truth
benchmarks.

See [the protocol](docs/PROTOCOL.md) and
[the architecture](docs/ARCHITECTURE.md) for design boundaries.

## Project incubator

GeoWeave remains the cartographic product. Non-cartographic applications are
tracked as independent domain projects so that legal, biomedical, CAD, 3D, and
knowledge-graph concerns do not leak into the map core.

- [Incubator catalogue](incubator/README.md) — short descriptions and local
  links for all 15 proposed projects;
- [Portfolio architecture](docs/PROJECT_PORTFOLIO.md) — what can be reused,
  adapted, rewritten, or researched;
- [Evidence-kernel draft](docs/EVIDENCE_KERNEL_DRAFT.md) — the proposed shared
  evidence lifecycle contract;
- [Evidence-kernel semantic reference](docs/EVIDENCE_KERNEL_REFERENCE.md) —
  executable canonicalization, atomic delta, branch, merge, and replay experiment;
- [Evidence contracts v0.1](contracts/evidence/v0.1/README.md) — draft JSON
  Schemas, canonical hashing, and conformance fixtures;
- [Repository roadmap](docs/REPOSITORY_ROADMAP.md) — extraction order,
  versioning, and anti-coupling rules;
- [Machine-readable catalogue](incubator/catalog.json) — planned repository
  names, status, and extraction waves.

An incubator folder is either a project charter or a bounded experimental
prototype, never a production package. The machine-readable catalogue is the
status source of truth. When a project passes its extraction gates, the folder
becomes a compatibility card linking to its independent repository.

## License

GeoWeave and the incubated code in this repository are distributed under the
[GNU Affero General Public License v3.0 only](LICENSE), SPDX identifier
`AGPL-3.0-only`.

