# LaserCalc V5 — Stages 1–3 Engineering Record

Baseline: V4 commit `6d07c95cdb66aff6e3e0354b54e163f692d5ca9f`.
Working branch: `v5/major-nesting-overhaul`.

## Stage 1 — Baseline audit and reproducible failure coverage

- Confirmed the engine uses deterministic greedy placement per input ordering, followed by multi-start comparison.
- Confirmed the placement validator treats each outer contour as a solid obstacle; internal voids are not subtracted, so hole nesting is prohibited by construction.
- Confirmed current strategy comparison can improve order but does not move placements globally after each greedy run.
- Identified the central architectural limitation: sheet allocation happens incrementally inside a run, and earlier placements are immutable for the remainder of that run.
- Existing benchmark uses 32 generated parts and compares edge versus contour-vertex candidate generation; it does not isolate the reported 10–15 scattered-parts regression.

Acceptance evidence required before Stage 1 can be called fully verified:
- Dedicated 10–15-part regression fixture.
- Reproducible V4 baseline and V5 result with sheet count, placed/unplaced counts, utilization and runtime.

## Stage 2 — Search bounds and geometry-aware ordering

- Added a conservative area-based sheet lower-bound estimator.
- The estimator subtracts internal-void area from material demand, but does not treat voids as nestable space.
- Added bounding-box and perimeter-density orderings to the deterministic multi-start strategy set.
- The lower bound is a search reference only; it is not presented as a proven achievable layout or global optimum.

## Stage 3 — Regression qualification

- Added a dedicated scattered-parts regression test covering 12 irregularly sized rectangular parts.
- The test compares optimized output against the deterministic source-order baseline and asserts that optimization cannot increase sheet count or unplaced count.
- The test also checks that every requested source part is represented exactly once in placed or unplaced output and that accepted placements have no validation diagnostics.

## Current verification boundary

The GitHub repository edit operations have committed the source and test changes to the V5 branch. Runtime Python/Rust/UI/installer tests have not yet been executed in this environment; no passing test or release claim is made until CI or a local build provides evidence.
