# LaserCalc V5 — Stages 1–3 Engineering Record

Baseline: V4 commit `6d07c95cdb66aff6e3e0354b54e163f692d5ca9f`.
Working branch: `v5/major-nesting-overhaul`.
Isolation: all changes in this record are on the V5 branch; no merge to main or V4.

## Stage 1 — Baseline audit and reproducible failure coverage

- [x] Confirmed the V4 engine uses deterministic greedy placement per input ordering, followed by multi-start comparison.
- [x] Confirmed the placement validator treats each outer contour as a solid obstacle; internal voids are not subtracted, so hole nesting is prohibited.
- [x] Identified the key limitation: placements are immutable within a greedy run; later parts cannot trigger a move/repack of earlier placements in that same run.
- [x] Added a dedicated deterministic 12-part scattered-parts fixture representing the reported 10–15-part failure class.
- [x] Added a reproducible V4-compatible source-order baseline and V5 comparison reporting sheet count, placed/unplaced counts, utilization, runtime, and candidate evaluations.
- [x] Added strict fixture acceptance assertions: all parts placed, fewer sheets than baseline, and zero validation diagnostics.

**Evidence:** V5 nesting workflow run `53177662016` passed the then-current 67-test engine suite and scattered-parts benchmark. The fixture result recorded a reduction from 4 sheets to 3 and utilization from 66.375% to 88.5%. This is evidence for this fixture only, not proof of global optimality or universal improvement.

## Stage 2 — Search bounds, ordering, and global repacking

- [x] Added a conservative area-based sheet lower-bound estimator. Internal void area is excluded from material demand but voids remain forbidden placement space.
- [x] Added deterministic geometry-aware orderings: largest area, largest bounding box, longest side, alternating large/small, compactness, smallest area, perimeter density, and thin-parts-first.
- [x] Preserved original source-part identity and remapped unplaced indices after reordered runs.
- [x] Added a bounded aggregate candidate-evaluation budget and cooperative cancellation between strategies and inside candidate search.
- [x] Added early termination when a complete layout reaches the conservative area lower bound; further ordering runs cannot reduce sheet count below that bound.
- [x] Added a seed-informed sparse-sheet-first global repack pass: it takes the least-filled sheet's source parts first, then reinserts the complete source set from scratch through the existing bounded placement engine.
- [x] Repack preserves source identity, uses the same independent collision/bounds/spacing validator, and does not use internal voids as available space.
- [x] Reserved one strategy slot for the consolidation pass so the aggregate candidate budget remains bounded.
- [x] Added a regression assertion that the consolidation pass is actually exercised when the lower bound has not been reached.
- [x] Expanded adversarial coverage for nonzero part spacing, optimizer-level internal-void exclusion, and validation of every published placement snapshot.
- [x] Added a concave L-shaped contour plus triangle, tall-thin, wide-thin, and square mixed-shape regression fixture.
- [ ] Run the updated tests and benchmark on the final Stage 2 commit and record runtime/candidate-budget impact.

**Status: implementation added; validation remains open.** This is a bounded whole-layout repack heuristic, not a mathematical global optimizer and not a guarantee that every sparse sheet can be eliminated.

## Stage 3 — Regression qualification

- [x] Added a dedicated 12-part scattered-parts regression module.
- [x] Asserted strict sheet-count reduction against the deterministic source-order baseline on the fixed fixture.
- [x] Asserted all source handles are accounted for exactly once across placed and unplaced results.
- [x] Asserted complete placement and zero final-layout diagnostics for the fixture.
- [x] Added a benchmark that fails if parts remain unplaced, sheet count is not reduced, or validation diagnostics occur.
- [x] Added the regression module to the full Python CI command.
- [x] Added a deterministic identical-input/settings regression and a lower-bound sanity assertion.
- [x] Added a regression that verifies the seed-informed consolidation pass is reached when a complete layout remains above the area lower bound.
- [x] Added spacing-preservation, optimizer-level hole-exclusion, per-snapshot geometry-validation, and concave/mixed-shape regressions.
- [x] Corrected the global-repack trigger test after CI exposed that the original fixture hit the area lower bound and correctly early-stopped before repacking. The replacement fixture uses three 60×20 bars on a 100×50 sheet: area lower bound 1, geometric minimum 2.
- [x] Updated benchmark output to identify the consolidation heuristic explicitly.

**Verification boundary:** V5 run `53179093272` on `feec6c5753feceb221006003d51d81a0a9c42f94` ran 72 tests and exposed one invalid test expectation: its fixture had already reached the area lower bound, so the optimizer correctly skipped consolidation. The trigger fixture was replaced in `4e574b2cdc182e04a7a98ae1c7b2fb2385704710`. The V5 workflow and full CI have been triggered again for this corrected head; final pass/fail evidence is still pending. Do not mark Stage 3 closed until both runs complete successfully.

## Current gate

- Stage 1: implementation and fixed-fixture evidence complete.
- Stage 2: multi-start, bounded global repack, lower-bound early stopping, spacing and hole safeguards, plus concave/mixed-shape coverage are implemented; final runtime validation remains open.
- Stage 3: expanded regression suite is in place. CI caught and corrected a test-fixture assumption; rerun of V5 tests and full CI on the corrected head remains open.
- No merge or PR to main/V4 is authorized.
