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
- [ ] Implement a distinct sheet-consolidation/global-repack pass that can remove a low-utilization sheet by relocating its parts across the remaining sheets, rather than relying only on independent full-input ordering runs.
- [ ] Add adversarial regression fixtures proving consolidation works across multiple shapes and sheet-utilization patterns, with no regressions in spacing, bounds, source identity, or hole prohibition.
- [ ] Run the updated tests and benchmark on the final Stage 2 commit and record runtime/candidate-budget impact.

**Status: not complete.** Multi-start ordering and lower-bound pruning are implemented, but they do not yet satisfy the separate global sheet-consolidation requirement. Do not describe the current optimizer as a global optimum solver.

## Stage 3 — Regression qualification

- [x] Added a dedicated 12-part scattered-parts regression module.
- [x] Asserted strict sheet-count reduction against the deterministic source-order baseline on the fixed fixture.
- [x] Asserted all source handles are accounted for exactly once across placed and unplaced results.
- [x] Asserted complete placement and zero final-layout diagnostics for the fixture.
- [x] Added a benchmark that fails if parts remain unplaced, sheet count is not reduced, or validation diagnostics occur.
- [x] Added the regression module to the full Python CI command.
- [x] Added a deterministic identical-input/settings regression and a lower-bound sanity assertion.

**Verification boundary:** the prior successful V5 run `53177662016` predates the latest lower-bound early-stop and determinism-test commits. GitHub currently reports no push-triggered workflow run for the latest commit `0c2cdc028197ef77a93554dcf69ce27815e52545`; therefore the latest changes are not yet CI-verified. Do not mark Stage 3 finally closed until the current branch head passes the required CI run.

## Current gate

- Stage 1: implementation and fixed-fixture evidence complete.
- Stage 2: open; true global sheet consolidation/repacking remains.
- Stage 3: tests and benchmark are in place; latest commits still require CI verification.
- No merge or PR to main/V4 is authorized.
