# LaserCalc V3 Nesting — Phase 7 DXF Export and Re-import Validation

- Status: In progress — export verification hardened; mixed-operation export remains an acceptance blocker.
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
6. [x] Regression tests cover layer drift, color drift, non-finite tolerance, and open operation paths being blocked rather than silently dropped.
7. [x] Each verified sheet now has a SHA-256 digest recorded in the manifest; a regression checks the digest against the actual DXF bytes.
8. [x] Existing deterministic names, manifest provenance, no-overwrite publication, cancellation cleanup, and partial-layout rejection remain in force.

## Remaining Phase 7 acceptance blockers

- [ ] Add an explicit per-source-layer operation mapping contract for Cut / Vector Engrave / Score / Ignore. No default inference.
- [ ] Retain open and closed operation paths as part-associated geometry through quantity expansion, rotation, translation, and multi-sheet allocation.
- [ ] Export each operation to its explicit mapped output layer in both preserve-source and standardized modes.
- [ ] Make Ignore an explicit operator choice and report ignored source entities in the manifest; never silently omit them.
- [ ] Extend the re-import verifier to validate operation counts, mapped layers/colors, open-vs-closed path state, transformed coordinates, and manifest-to-DXF identity.
- [ ] Add UI controls for explicit mapping and clear blocking diagnostics for unmapped/stale layers.
- [ ] Extend versioned RPC and generated TypeScript/schema contracts; remove the all-contours-are-cut shortcut only after the replacement is fully wired end-to-end.
- [ ] Add Windows WebView2 E2E for mixed cut + engraving + score geometry and export-disabled behavior.
- [ ] Run all CI jobs on the final Phase 7 implementation head.

## Current safe behavior

The current contract requires explicit confirmation that every imported closed contour is a cut contour. Open paths produce a blocking grouping diagnostic. This is intentionally conservative: it prevents a DXF from being declared exported while engraving/score geometry has been omitted. This is not considered full Phase 7 completion.

## Review boundary

Phase 7 PR must remain Draft until all blockers above pass. Do not merge to `main` or `integration` without explicit user approval.
