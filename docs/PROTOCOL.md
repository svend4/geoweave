# GeoWeave protocol v0.1

GeoWeave treats the map as an evidence-bearing, versioned model. A rendered
image is a view of that model, not the source of truth.

## Identity

Identifiers are stable strings. Boundary identity is always composite:

```text
(fragment_id, edge_id)
```

An `edge_id` is never assumed to be globally unique on its own. Features,
deltas, scenes, hypotheses, and fragments each have their own stable ID.

## Evidence chain

```text
MapFragment
  -> BoundarySignature
  -> MatchHypothesis
  -> Placement
  -> MapSceneSpec
  -> MapDelta
  -> VerificationReport
```

Every accepted seam remains linked to:

- the two source fragment and boundary IDs;
- component scores produced by the matcher;
- the resulting confidence;
- human- or machine-readable evidence;
- accepted and rejected alternatives.

## Scene snapshot

A `MapSceneSpec` contains:

- `scene_id`;
- an explicit `crs`;
- a monotonic `revision`;
- stable feature IDs;
- content-addressable asset references.

Geometry follows GeoJSON shapes. Coordinates are interpreted only in the
declared CRS.

## Delta

A delta contains:

- `delta_id`, used as an idempotency key;
- `base_revision` and `new_revision`;
- `base_hash` and `new_hash`;
- author and timestamp;
- operations addressed by stable feature ID.

Supported MVP operations are:

- `upsert`: create or replace one feature;
- `delete`: remove one feature;
- `move`: translate a feature geometry;
- `style`: patch presentation properties without changing geometry.

The receiver rejects a delta when its base revision or base hash does not match
the current snapshot. Applying the same `delta_id` twice is a no-op.

## Initial assets

Semantic deltas do not recreate unknown source pixels. Raster assets must be
transferred at least once and referenced by immutable URI or content hash.
After that, placements, seams, styles, annotations, and confidence updates can
be synchronized as small deltas.

## Authority

Version 0.1 uses one authoritative store with optimistic concurrency. This is
deliberate: an offline multi-author CRDT is outside the MVP. The append-only
delta history is designed so a CRDT or signed operation log can be added later
without changing feature identity.

