# LaserCalc V5 — Stages 1–3 Engineering Record

Canonical live checklist: `docs/architecture/LASERCALC_V5_DEVELOPMENT_CHECKLIST.md`

V4 baseline: `6d07c95cdb66aff6e3e0354b54e163f692d5ca9f`
Active isolated continuation: `v5/continuation-stage1-7`
Continuation base: QA branch head `b6544b3d2f6c1aa3e4017e05a285db18e3114482`
CI-qualified source commit: `eaf2aca8d80b82ce62bf4df3691c30910d7ffa23`

No merge was made to `main`, V4, the original V5 branch, or the QA branch.

## Stage 1 — Repository audit and baseline

- [x] Verified the V4 baseline and the current V5/QA branch divergence.
- [x] Confirmed the greedy placement limitation: within one greedy run, earlier placements are not moved when later parts encounter poor residual space.
- [x] Confirmed the current engine uses deterministic geometry-aware ordering, bounded candidate search, whole-layout sparse-sheet-first repacking, and independent geometry validation.
- [x] Confirmed internal voids remain solid forbidden placement regions; hole nesting is prohibited.
- [x] Added and benchmarked a deterministic 12-part scattered-parts fixture.
- [ ] The exact production DXF that previously generated 15 sheets is not present in the repository tree. The available Project Library DXFs cannot be identified as that exact input. Its original V4 baseline and V5 acceptance remain blocked until the exact file is supplied.

The 12-part fixture is synthetic evidence only. It is not a substitute for the real 15-sheet failure.

## Stage 2 — Search architecture and global repacking

- [x] Retained multi-start geometry-aware ordering and bounded candidate budgets.
- [x] Retained the conservative area-based sheet lower bound as a bound, not a guarantee of geometric packability.
- [x] Continued bounded strategies after reaching the area lower bound so equal-sheet-count arrangements can still be compared.
- [x] Kept sparse-sheet-first whole-layout repacking eligible after the lower bound is reached.
- [x] Preserved the best valid complete result and all independent collision, bounds, spacing, margin, rotation, and source identity checks.
- [x] Added regression tests proving repacking still runs at the lower bound and that compact layouts outrank more fragmented layouts at the same sheet count.

## Stage 3 — Geometry and multi-objective ranking

- [x] Preserved concave/irregular geometry handling and strict hole-nesting exclusion.
- [x] Ranked feasibility first, then sheet count, then bounding-envelope fragmentation, vertical compactness, and candidate evaluations.
- [x] Replaced the old total-waste tie-breaker: for fixed sheet dimensions and a fixed part set, total sheet waste is constant at equal sheet count and cannot rank two arrangements.
- [x] Added benchmark reporting for bounding-envelope waste.
- [ ] NFP/Minkowski and simulated-annealing alternatives have not been claimed as implemented; further techniques will be benchmarked only if the production DXF demonstrates a need.

## Verified evidence

- Dedicated V5 nesting workflow on `9c0e63da4e9d95468b769f37c38e89bc1af924cd`: 75 tests passed.
- Full CI on `eaf2aca8d80b82ce62bf4df3691c30910d7ffa23`: 183 Python tests, frontend syntax/type/build checks, Rust core/SQLite/refund/sidecar tests, dependency audit, and Windows WebView2 E2E all passed.
- Windows WebView2 E2E: 6/6 spec files passed; nesting workflow 4/4 tests passed. The scroll audit recorded a 0 px document scroll delta during successive live placement snapshots.
- Synthetic 12-part benchmark: V4-compatible source-order baseline 4 sheets, 66.375% utilization, 0 unplaced; V5 3 sheets, 88.5% utilization, 0 unplaced. V5 runtime 0.905 s in that run, with zero validation diagnostics. Bounding-envelope waste decreased from 210 to 138 mm².

This is a bounded heuristic and does not prove a global optimum. Real-world 15-sheet acceptance remains pending the exact original DXF.
