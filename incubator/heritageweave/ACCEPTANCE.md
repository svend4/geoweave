# HeritageWeave acceptance protocol

Status: provisional protocol for MVP-0  
Applies to: the bounded HeritageWeave spike

## Evaluation rules

Metrics are computed from immutable predictions and ground truth. A curator's
acceptance rate is a workflow metric, not a substitute for correctness.

Ground truth is used by evaluation code only. It must not be included in
matcher input, branch ranking or a production EvidenceBundle.

All image distances are evaluated on held-out correspondences or held-out
boundary samples. Training correspondences used to estimate a homography are
not used to report its accuracy.

Unless a row explicitly says “top three”, the Gate A adjacency precision and
recall thresholds apply to the highest-ranked branch. Every retained branch is
still reported separately. Deliberately incomplete alternative branches may
have lower recall; they do not invalidate a correct top-ranked branch when the
top-3 union and complete-branch requirements are also met.

## Metric definitions

### Adjacency precision and recall

An adjacency is an unordered pair of fragment interfaces. Direction and
serialization order do not create a second adjacency.

~~~text
precision = TP / (TP + FP)
recall    = TP / (TP + FN)
~~~

An accepted join is a prediction. A ground-truth seam is the positive class.
When no positive prediction exists, precision is reported as undefined rather
than silently set to one.

### Top-3 adjacency recall

Top-3 adjacency recall is computed from the union of joins present in the three
highest-ranked compatible branches:

~~~text
top3_recall = ground-truth seams present in any top-3 branch
              / all ground-truth seams
~~~

The report also states whether one complete ground-truth branch appears in the
top three. The two measurements are not interchangeable.

### Reprojection RMSE

For held-out corresponding points `x_i` and `y_i`, project `x_i` through the
estimated homography, divide by its homogeneous coordinate and compute:

~~~text
RMSE = sqrt(mean(||project(H, x_i) - y_i||^2))
normalized_RMSE = RMSE / source_fragment_diagonal
~~~

Median and P95 are reported across joins. Invalid projections are failures, not
discarded samples.

### Seam distance

The seam metric is the symmetric P95 Hausdorff distance between transformed
mask-boundary samples. It is normalized by the diagonal of the union bounding
box. P95 is used instead of the maximum because damaged boundaries may contain
isolated outliers; the maximum remains available in the raw report.

### Calibration

If a value is called `probability` or `confidence`, it is evaluated against
binary join correctness with:

- Brier score;
- expected calibration error using five equal-count bins;
- calibration profile ID and version.

An uncalibrated fusion value must be named `rank_score`. Missing channels are
excluded by an explicit fusion policy and recorded as `unavailable`; they are
not inserted as zeroes.

## Gate A — deterministic synthetic CI

The checked-in blueprint describes 12 fragments in a 4-column × 3-row grid and
exactly 17 true seams.

| Requirement | Threshold |
|---|---:|
| Fragment count | 12 |
| Ground-truth seam count | 17 |
| Adjacency precision | 1.00 |
| Adjacency recall | 1.00 |
| Complete ground-truth branch in top three | required |
| Median held-out reprojection RMSE | ≤ 0.5 px |
| P95 held-out reprojection RMSE | ≤ 1.5 px |
| Replay result-hash equality | 100% |
| Source and mask mutation | 0 bytes |

The same pinned environment must produce identical candidate IDs, stable
candidate ordering and the same reconstructed snapshot hash in three
consecutive runs.

The current in-memory S0 slice exercises held-out keypoint reprojection and
deterministic replay, but it is not yet a complete Gate A run. In particular,
the checked-in blueprint has not materialized raster and mask bytes, so the
zero-byte source/mask mutation requirement cannot yet be measured. Equality of
frozen in-memory fragment observations is a useful precursor, not a substitute
for that byte-level check. Its contour rank also uses the complete synthetic
interface after a keypoint-derived transform; that raw rank is not reported as
held-out seam accuracy.

Negative cases must reject:

- a mismatched content hash;
- an absent or dimensionally incompatible mask;
- a duplicate stable ID;
- a non-finite homography;
- too few correspondences;
- a dangling object reference;
- reuse of one interface by two joins in the same branch;
- an undeclared unavailable/error channel;
- a decision targeting an unknown branch or join.

This synthetic gate verifies the pipeline and invariants. It is not evidence of
accuracy on historical material.

## Gate B — first real licensed dataset

The first real dataset contains 10–30 fragments and an independent ground truth
or signed expert protocol.

| Requirement | Threshold |
|---|---:|
| Adjacency precision | ≥ 0.90 |
| Adjacency recall | ≥ 0.80 |
| Top-3 adjacency recall | ≥ 0.95 |
| Median normalized reprojection RMSE | ≤ 0.005 |
| P95 normalized symmetric seam distance | ≤ 0.01 |
| Joins with complete provenance and channel states | 100% |
| Replay result-hash equality | 100% |
| Source and mask mutation | 0 bytes |

For 30 fragments, a provisional engineering budget is 60 seconds wall time and
2 GiB peak resident memory on the recorded reference machine. The report must
name CPU, memory, operating system, Python version, vision-library version and
algorithm environment digest.

Every retained join records:

- source and target interface IDs;
- homography convention and matrix;
- matcher and estimator IDs and versions;
- parameters and random seed;
- correspondence count, inlier count and residual summary;
- separate status and score for every evidence channel;
- source artifact and observation references.

## Gate C — independent repository extraction

Extraction requires all of the following:

1. Gate B passes separately on two independent licensed datasets.
2. Dataset selection, exclusions and failure cases are documented.
3. If probability/confidence is published, aggregate Brier score is at most
   0.15 and ECE is at most 0.10. Otherwise the output remains `rank_score`.
4. Beam search does not reduce precision and either improves top-3 recall over
   greedy by at least five percentage points or the absence of improvement is
   reported and no innovation claim is made for it.
5. Median curator review time is at least 25% lower than an unranked candidate
   list under the same review protocol.
6. There are no imports of GeoWeave internal packages and no copied kernel
   implementation.
7. Contract conformance, migration, data licence and code licence decisions are
   explicit.
8. The project has its own CI, threat model, roadmap, release cadence,
   maintainer and reference environment.

Small-sample calibration is unstable. Gate C calibration is computed over the
combined two-dataset join population and must include sample count and a
bootstrap confidence interval; a point estimate alone is insufficient.

## Required report

Each evaluation emits a machine-readable metrics record and a short human
report containing:

- dataset and licence identifiers;
- immutable manifest and ground-truth hashes;
- algorithm/environment identities;
- all metrics above, with numerator and denominator;
- greedy and beam results side by side;
- runtime and memory;
- unavailable/error channel counts;
- curator protocol and timing summary;
- known failures and any manual exclusions.
