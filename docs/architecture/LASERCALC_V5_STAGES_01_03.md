# LaserCalc V5 — Engineering and QA Record

Baseline: V4 commit `6d07c95cdb66aff6e3e0354b54e163f692d5ca9f`.
Implementation branch: `v5/major-nesting-overhaul`.
Release qualification branch: `qa/v5-stage4-release-qualification`.
Isolation: no changes are merged to `main` or V4; no PR is authorized.

## Stage 1 — Baseline audit and reproducible failure coverage

- [x] Confirmed V4 uses deterministic greedy placement per input ordering, followed by multi-start comparison.
- [x] Confirmed the validator treats each outer contour as a solid obstacle; internal voids are not usable nest space.
- [x] Identified the key limitation: placements are immutable within a greedy run, so later parts cannot trigger a whole-layout repack.
- [x] Added a deterministic 12-part scattered-parts fixture representing the reported 10–15-part failure class.
- [x] Added a reproducible source-order baseline and strict assertions for complete placement, fewer sheets, and zero validation diagnostics.

**Evidence:** the fixed fixture reduced sheet usage from 4 to 3 and increased utilization from 66.375% to 88.5%. This is evidence for that fixture only, not a guarantee of global optimality or universal improvement.

## Stage 2 — Search bounds, ordering, and repacking

- [x] Added a conservative area-based sheet lower-bound estimator.
- [x] Added deterministic geometry-aware orderings: largest area, largest bounding box, longest side, alternating large/small, compactness, smallest area, perimeter density, and thin-parts-first.
- [x] Preserved source-part identity and remapped unplaced indices after reordered runs.
- [x] Added a bounded aggregate candidate-evaluation budget and cooperative cancellation.
- [x] Added early termination when a complete layout reaches the area lower bound.
- [x] Added a sparse-sheet-first whole-layout repack pass that reinserts the full source set from scratch.
- [x] Kept the independent collision, bounds, and spacing validator; internal voids remain forbidden placement space.
- [x] Reserved one strategy slot for consolidation so the candidate budget remains bounded.

**Status:** implementation and regression coverage complete. This is a bounded heuristic, not a mathematical global optimizer and not a guarantee that every sparse sheet can be eliminated.

## Stage 3 — Engine regression qualification

- [x] Added deterministic scattered-parts, source identity, completeness, diagnostics, lower-bound, spacing, hole-exclusion, and per-snapshot validation tests.
- [x] Added concave L-shape and mixed-shape regression coverage.
- [x] Corrected the repack-trigger fixture after CI exposed that the original fixture correctly early-stopped at the area lower bound.
- [x] Ran the V5 engine suite: 73 tests passed.
- [x] Benchmarked the 12-part fixture: source-order greedy 4 sheets; optimized V5 3 sheets; all 12 placed; 0 unplaced; runtime approximately 1.65× the baseline.

## Stage 4 — Desktop UI and release qualification

- [x] Serialized UI event polling to prevent overlapping notification requests.
- [x] Prevented stale/out-of-order progress snapshots from replacing newer snapshots.
- [x] Preserved the last fully placed live snapshot while later strategies emit partial layouts, keeping the exact visible layout actionable.
- [x] Preserved the final preview after job completion to prevent a page-height collapse and scroll jump.
- [x] Made operator approval sequence-specific and atomic; a short bounded grace period lets the WebView render the final complete snapshot before the acceptance window closes.
- [x] Added WebView2 coverage for multi-DXF import, layer mapping, live preview, exact operator approval, export validation, export-disabled behavior, and active-job cancellation.
- [x] Full Windows WebView2 E2E suite passed: 6 spec files, including 4 Nesting scenarios.
- [x] Full CI passed on QA commit `437672daa0501071ba291aaf7cef89b333d3e89c`: frontend/Python contracts, Rust core, dependency audit, and Windows WebView2 E2E.
- [x] Added atomic, idempotent operator approval (a second approval request cannot replace the first accepted snapshot); the RPC regression test covers this.
- [x] Re-ran full CI after the acceptance-idempotency and documentation update: QA commit `5df2cf42adc36be202735804930ecaebe16668d0`, workflow run `53186521274` passed all jobs.
- [ ] Build and verify the offline Windows x64 NSIS installer from the final QA branch head; record final artifact size and SHA-256.

## Safety and release constraints

- Hole nesting remains prohibited. Internal voids are never treated as free placement space.
- Export uses the validated final layout; it must not rerun nesting.
- The global repack pass is bounded and heuristic; no global-optimum claim is made.
- Do not merge, publish, or create a PR to `main` without explicit user approval.
