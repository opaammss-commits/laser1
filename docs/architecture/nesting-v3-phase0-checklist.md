# LaserCalc V3 Nesting — Phase 0 Checklist

- Status: In progress
- Date opened: 2026-12-31
- Base: `qa/v2-ui-ux-review`
- Work branch: `qa/nesting-v3-phase-0`
- Architecture decision: `docs/architecture/ADR-010-nesting-v3.md`

## 1. Repository and baseline audit

- [x] Confirm repository: `opaammss-commits/laser1`.
- [x] Confirm V2 visual baseline: `qa/v2-ui-ux-review`.
- [x] Confirm existing Nesting workspace is UI-only and explicitly disables engine-dependent actions.
- [x] Confirm Python sidecar uses framed JSON-RPC 2.0 over stdio.
- [x] Confirm DXF analysis/measurement exists but is not a nesting geometry kernel.
- [x] Confirm Tauri/Rust desktop boundary and Windows sidecar packaging are already present.
- [x] Confirm current engine capabilities do not include a nesting method.
- [x] Confirm open Draft PRs #18 and #20; neither is merged.
- [x] Confirm `main` remains outside this workstream and must not be changed.

## 2. Accepted product requirements

- [x] Multiple DXF files per job.
- [x] Quantity configurable per imported file; expand instances in memory.
- [x] Configurable sheet dimensions; initial default 600 x 900 mm.
- [x] Multi-sheet allocation when parts do not fit.
- [x] Configurable spacing (existing UI default 0.1 mm) and sheet margin (existing UI default 1 mm).
- [x] Arbitrary-angle rotation with configurable angular increment.
- [x] Optional fixed orientation, rotation lock, and per-project/per-part allowed angle restrictions.
- [x] Grain/direction constraint controls.
- [x] Engraving remains associated with its part by default; operation handling is user-selectable.
- [x] Clearance mode selectable between geometric boundaries and toolpath centerlines; kerf must be explicit when required.
- [x] Configurable curve approximation tolerance.
- [x] Balanced objective across sheet count, waste/utilization, and runtime.
- [x] Both DXF output modes: preserve source layers/colors or use standardized mapped layers.
- [x] One output DXF per produced sheet.
- [x] No placement inside holes/cutouts/internal voids.
- [x] Source DXF files remain unchanged.

## 3. Architecture and contracts

- [x] Retain React/TypeScript + Tauri/Rust + Python sidecar.
- [x] Retain framed JSON-RPC 2.0 over stdio.
- [x] Keep nesting engine independent from finance, SQLite business rules, and other application modules.
- [x] Define LaserCalc-owned geometry interfaces; do not expose third-party geometry objects over RPC.
- [x] Define provenance and stable part-instance identity.
- [x] Define hard geometry invariants and structured diagnostics.
- [x] Define progress, cancellation, timeout, and deterministic-result requirements.
- [x] Define output re-import validation as a mandatory export gate.
- [x] Write the machine-readable JSON-RPC V1 request/response/progress schema proposal at `docs/architecture/schemas/nesting-rpc-v1.schema.json` (generated language bindings intentionally deferred until contract review).
- [x] Reserve contract version `1.0` and document the capability/version negotiation requirement; runtime capability registration remains Phase 1 integration work.
- [x] Specify opaque Tauri-issued source-file tokens; arbitrary renderer paths are prohibited by the contract.

## 4. Dependency and algorithm evaluation

- [ ] Benchmark `ezdxf` read/write behavior for required entities and layer/color preservation.
- [ ] Benchmark `Shapely` topology, validity, predicates, and collision operations on representative DXF geometries.
- [ ] Benchmark `Pyclipper` offset robustness and integer scaling under small clearances/tolerances.
- [x] Record preliminary licenses and transitive GEOS/Clipper license obligations in `nesting-v3-phase0-findings.md`; final pinned-version SBOM remains a release gate.
- [ ] Verify Windows/PyInstaller packaging, binary size, and offline operation.
- [ ] Prototype correctness-first placement (bottom-left / bottom-left-fill) with deterministic fixtures.
- [ ] Evaluate NFP candidate generation only after baseline geometry and collision validation pass.
- [x] Define the benchmark dimensions and runtime-budget requirements; concrete fixture corpus and measured baselines are Phase 1/4 gates.

## 5. Test and acceptance plan

- [ ] Create deterministic fixtures for circles, rectangles, rotated rectangles, irregular polygons, concave contours, and mixed line/arc/polyline/spline curves.
- [ ] Add fixtures for nested blocks/transforms, non-millimeter units, unitless files, open contours, self-intersections, duplicate contours, and non-planar geometry.
- [ ] Verify internal voids remain empty and are never used as placement regions.
- [ ] Verify quantity expansion, stable instance identity, and multi-sheet overflow.
- [ ] Verify rotation increments, locked orientation, and grain-direction constraints.
- [ ] Verify engraving follows its part under transforms and every selectable operation mode.
- [ ] Verify spacing under both clearance modes, including missing-kerf rejection.
- [ ] Verify both DXF export modes preserve required layers/colors and operation grouping.
- [ ] Re-import each output DXF and compare expected geometry, units, layers, counts, and bounds.
- [ ] Add property-based tests for no-overlap, sheet bounds, spacing, and deterministic repeatability.
- [ ] Define real CorelDRAW sample acceptance procedure with trusted dimensions and layer expectations.
- [ ] Define performance gates for small, medium, and large jobs; report runtime rather than claiming global optimality.

## 6. Risks to close before implementation

- [ ] DXF units may be missing or wrong; never guess physical scale.
- [ ] INSERT/MINSERT, OCS/WCS, bulges, splines, ellipses, and block transforms can alter geometry.
- [ ] Open/ambiguous contours cannot safely be treated as closed parts without user-visible resolution.
- [ ] Toolpath-based clearance depends on explicit kerf/offset semantics.
- [ ] Preserving original layer/color semantics while rotating and splitting per-sheet outputs requires provenance.
- [ ] Geometry libraries may introduce numerical edge cases and packaging overhead.
- [ ] Optimization runtime can grow rapidly with part count, angle steps, and complex curves.
- [ ] Source DXF must never be mutated or overwritten.

## 7. Phase 0 completion gate

Phase 0 is complete only when:

1. This ADR and checklist are committed on the isolated work branch.
2. A machine-readable RPC contract outline and error-code catalogue are reviewed.
3. Dependency/license/packaging findings and a reproducible benchmark plan are recorded.
4. Test fixtures and acceptance criteria are specified.
5. The branch has a successful applicable CI run, or every CI failure is triaged with evidence and explicitly recorded as blocking. Existing baseline run `52834878791` has a separately documented WebView2 business-payment E2E failure; it is not a Nesting regression.
6. A Draft PR is opened for review against the agreed baseline branch.
7. No application runtime behavior has been changed in Phase 0.

No merge to `main` or `integration/first-complete-release` is included in this phase.

## Phase 0 execution notes

- Isolated branch created: `qa/nesting-v3-phase-0`, based on `qa/v2-ui-ux-review`.
- Architecture ADR, machine-readable JSON-RPC proposal, dependency/CI findings, and this checklist are documentation-only changes. No application runtime code, UI, dependencies, or main/integration branches were modified.
- Existing QA baseline CI run `52834878791`: frontend/contracts/Python, Windows Rust/sidecar, and dependency audit passed. The WebView2 E2E job failed at the unrelated business payment assertion in `tests/e2e/business-workflow.spec.mjs:62`; details are recorded in `nesting-v3-phase0-findings.md`.
- Existing offline installer run `52834878744` succeeded; it is not proof of Nesting functionality.
- Remaining Phase 0 validation: parse/validate the JSON Schema, trigger CI on this isolated branch, open the Draft review PR, and record the final run outcome.
