# LaserCalc V3 Nesting — Phase 2 Placement Foundation

- Status: Started — design and contract stage
- Base: `qa/nesting-v3-phase-1-geometry`
- Work branch: `qa/nesting-v3-phase-2-placement-foundation`
- Scope: placement-domain contracts and validation plan only; no production placement engine until Phase 1 geometry is accepted.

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
3. [ ] Define immutable placement input/output contracts using only LaserCalc-owned geometry types.
4. [ ] Define a deterministic rotation-angle generator for arbitrary rotation increments.
5. [ ] Define sheet usable bounds from dimensions and configurable edge margin.
6. [ ] Define conservative part-to-part and part-to-sheet clearance validation.
7. [ ] Define collision checks against outer boundaries and internal voids; voids must remain forbidden placement areas.
8. [ ] Add property and regression tests for rotation, margin, spacing, containment, touching, and overlap.
9. [ ] Add deterministic candidate scoring and bounded search budgets.
10. [ ] Implement single-sheet placement only after the geometry and collision contracts pass.
11. [ ] Add multi-sheet allocation and independent final-layout validation.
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

## Current dependency

The first placement implementation is blocked until Phase 1 grouping and its Windows/Python CI checks are green. Starting this phase establishes the contract and test plan without allowing an unvalidated geometry model into production placement.


## First implementation slice

- `placement_config.py` is independent of the geometry engine and defines no placement decisions.
- Rotation candidates start at 0°, use the requested positive step, stay below 360°, are unique and deterministic, and are capped at 3,600 candidates.
- Part spacing accepts zero or a user-selected positive fractional millimeter value; negative, non-finite, boolean, and non-numeric values are rejected.
- Sheet usable bounds are calculated from explicit width, height, and edge margin; invalid or fully consumed sheet areas are rejected.
- This is only configuration groundwork. It does not rotate polygons, detect collisions, place parts, or allocate multiple sheets.
