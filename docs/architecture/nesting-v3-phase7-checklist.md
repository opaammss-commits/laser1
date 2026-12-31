# LaserCalc V3 Nesting — Phase 7 DXF Export and Re-import Validation

- Status: Implementation updated; automated acceptance and Windows mixed-operation E2E are pending CI verification.
- Current implementation head: operation mapping, path association, transform retention, mixed export/re-import, and ignore provenance are wired on this branch.
- Work branch: `qa/nesting-v3-phase-7-dxf-export-validation`
- Base: Phase 6 UI/RPC integration branch at `c56f3600a883ae0e1120666c633f503f2414997a`
- Architecture source: ADR-010, Phase 7.
- Scope: deterministic one-DXF-per-sheet export, explicit export modes, provenance manifest, re-import validation, and proof that unsupported operation geometry is never silently lost.

## Non-negotiable invariants

- Source DXFs remain byte-for-byte unchanged.
- Existing output files are never overwritten.
- Only complete layouts with no unplaced parts or final geometry diagnostics may be exported.
- Every output is reopened and validated before it can be reported as successful.
- DXF units are explicitly millimeters.
- No operation is inferred from layer names, colors, or CAD conventions.
- Open paths and unclassified operations must block export until an explicit mapping/handling contract exists.
- Internal voids remain forbidden placement regions; no hole nesting.
- No arbitrary renderer paths; output paths are resolved by the trusted native layer.

## Completed in this phase branch

1. [x] Re-import validation rejects non-finite verification tolerances (NaN and infinities).
2. [x] Re-import validation checks entity count, entity type, closed state, vertex count, ordered coordinates, and overall bounds.
3. [x] Re-import validation now also checks source layer identity in preserve-source mode.
4. [x] Re-import validation checks explicit ACI color and true-color values when present.
5. [x] Standardized export verification uses the same explicit mapping as the writer; it does not guess a layer.
6. [x] Regression tests cover layer drift, color drift, non-finite tolerance, and mixed open/closed operation paths.
7. [x] Explicit source-layer mapping supports CUT / VECTOR_ENGRAVE / SCORE / IGNORE with no name/color inference.
8. [x] Open and closed operation paths are associated with exactly one part and retained through rotation/translation and multi-sheet placement.
9. [x] Export writes operation paths to their mapped layers and re-import validates operation type, layer, open/closed state, and all vertices.
10. [x] Explicit IGNORE decisions are recorded in the export manifest.
11. [x] Each verified sheet has a SHA-256 digest recorded in the manifest; regression checks it against actual DXF bytes.
12. [x] Existing deterministic names, manifest provenance, no-overwrite publication, cancellation cleanup, and partial-layout rejection remain in force.

## Remaining Phase 7 acceptance blockers

- [ ] Confirm standardized-layer export for mixed operations and verify all configured operation layers/colors.
- [ ] Improve UI layer discovery/selection so operators can map actual source layers without manually typing JSON; current exact-name JSON mapping is explicit and safe but is a usability limitation.
- [ ] Add Windows WebView2 E2E using a mixed CUT + VECTOR_ENGRAVE + SCORE fixture, including open and closed operation paths.
- [ ] Run and pass the full CI matrix on the final Phase 7 implementation head.

## Current safe behavior

The current contract requires an explicit exact-name operation mapping for every imported layer. CUT must be closed; VECTOR_ENGRAVE and SCORE paths are associated with exactly one containing part and travel with that part. IGNORE is an explicit operator choice recorded in provenance. Unmapped layers and unassociated operation paths block the job. No operation is inferred from names or colors.

## Review boundary

Phase 7 PR must remain Draft until all blockers above pass. Do not merge to `main` or `integration` without explicit user approval.
