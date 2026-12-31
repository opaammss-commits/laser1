# LaserCalc V3 Nesting — Phase 2 Placement Foundation

- Status: Implementation complete — awaiting final full CI validation
- Base: `qa/nesting-v3-phase-1-geometry`
- Work branch: `qa/nesting-v3-phase-2-placement-foundation`
- Scope: deterministic greedy single-/multi-sheet placement baseline, conservative collision validation, and bounded search. Not a global-optimum guarantee.

## Non-negotiable product rules

- This is LaserCalc's own multi-sheet nesting engine, not a wrapper around another nesting application.
- Never place a part inside another part's internal void. Voids are obstacles belonging to their owning part.
- Keep arbitrary-angle rotation with a user-configurable angular step.
- Keep part spacing and sheet edge margin user-configurable.
- Optimize as a balance of sheet count, material waste, and runtime; do not optimize only one metric.
- Support user-defined sheet dimensions and automatic allocation to additional sheets.
- Preserve the original imported DXF; output generation is a separate, later gate.

## Phase 2 work sequence

1. [x] Create the Phase 2 branch from the current Phase 1 work branch.
2. [x] Record the placement constraints and acceptance gates in this checklist.
3. [x] Define immutable placement input/output contracts using only LaserCalc-owned geometry types.
4. [x] Define a deterministic rotation-angle generator for arbitrary rotation increments.
5. [x] Define sheet usable bounds from dimensions and configurable edge margin.
6. [x] Define conservative part-to-part and part-to-sheet clearance validation.
7. [x] Define collision checks against outer boundaries and internal voids; voids must remain forbidden placement areas.
8. [x] Add regression tests for rotation, margin, spacing, containment, touching, and overlap.
9. [x] Add deterministic candidate scoring and bounded search budgets.
10. [x] Implement single-sheet placement only after the geometry and collision contracts pass.
11. [x] Add multi-sheet allocation and independent final-layout validation.
12. [ ] Add export/re-import validation in a later phase gate.

## Required geometry hand-off from Phase 1

Phase 2 must consume only validated `PartGeometry` values:
- one validated outer contour;
- zero or more validated internal void contours;
- preserved source provenance;
- finite millimeter coordinates and bounds.

The Phase 2 contract must not accept raw DXF entities, unvalidated paths, or third-party geometry objects.

## Acceptance gates

- No part may overlap another part's outer material region.
- No part may cross the sheet's usable bounds or the configured edge margin.
- Configured spacing must be respected after every permitted rotation.
- Internal voids are treated as occupied/forbidden regions for placement; no part may be placed in a hole.
- Rotation generation must include 0 degrees, avoid duplicate equivalent angles, and be deterministic.
- The same input and settings must produce the same candidate order and deterministic result under the same search budget.
- Every completed layout must pass an independent final validation pass.
- If a geometry relationship is ambiguous, placement must stop with a diagnostic rather than guessing.

## Deliberately deferred

- DXF export and layer/color preservation modes.
- Engraving association and grain/direction restrictions.
- Kerf compensation and machine-specific cutting optimization.
- UI integration and progress visualization.
- Performance tuning beyond establishing bounded, reproducible search budgets.

## Dependency status

Phase 1 geometry normalization and provenance-aware grouping have passed the complete Python/frontend, Rust/Windows, security, and WebView2 CI suite. Phase 2 consumes only the validated `PartGeometry` contract.


## First implementation slice

- `placement_config.py` is independent of the geometry engine and defines no placement decisions.
- Rotation candidates start at 0°, use the requested positive step, stay below 360°, are unique and deterministic, and are capped at 3,600 candidates.
- Part spacing accepts zero or a user-selected positive fractional millimeter value; negative, non-finite, boolean, and non-numeric values are rejected.
- Sheet usable bounds are calculated from explicit width, height, and edge margin; invalid or fully consumed sheet areas are rejected.
- The configuration foundation is now used by the transform, collision-validation, and multi-sheet placement engine.


## Second implementation slice — transforms and conservative collision checks

- Added immutable placement output types that contain only LaserCalc-owned coordinates and metadata.
- Added deterministic coordinate transforms for arbitrary permitted rotation angles followed by translation.
- Added sheet-usable-bounds validation after transformation, so edge margin is checked against the actual rotated outline.
- Added part-to-part overlap and minimum-distance checks.
- Collision geometry intentionally uses each part's filled outer polygon rather than subtracting internal voids. A candidate placed wholly inside another part's hole is therefore still rejected as an overlap.
- Internal void contours are transformed and retained as metadata, and are checked to remain strictly inside their owning outer contour.
- Added regression tests for rotation, void preservation, forbidden hole nesting, configured spacing, valid clearance, and sheet-edge margin.
- The new placement geometry test module is included in the Python CI command.
- Candidate generation, deterministic scoring, bounded search, and multi-sheet allocation are now implemented as a greedy baseline; they are not a global optimum solver.


## Third implementation slice — deterministic multi-sheet engine

- Added `nest_parts_multi_sheet` as a LaserCalc-owned baseline engine.
- Uses deterministic rotation candidates and stable edge-aligned placement candidates.
- Searches existing sheets first and allocates a new sheet only when no valid candidate is found on current sheets.
- Candidate evaluation is bounded per part (default 20,000; hard maximum 100,000) to prevent unbounded work.
- Candidate scoring compacts layouts toward the bottom-left by minimizing the resulting top edge, then right edge, then stable coordinate/angle tie-breaks.
- Every candidate passes the shared sheet-boundary, part-overlap, and configured-clearance validator.
- A separate final validation pass checks each completed sheet against all peer placements.
- Results report per-sheet usable area, material area, waste area, candidate evaluations, unplaced parts, and final validation diagnostics.
- Added regression coverage for single-sheet placement, multi-sheet allocation, oversized parts, bounded search, and deterministic repeatability.
- The algorithm is a deterministic greedy baseline, not a global optimum guarantee. Advanced backtracking, heuristic comparison, DXF export, and UI integration remain later-phase work.
