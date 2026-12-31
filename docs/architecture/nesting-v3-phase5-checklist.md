# LaserCalc V3 Nesting — Phase 5 Multi-Sheet Allocation

- Status: Complete — all Phase 5 acceptance gates passed
- Work branch: `qa/nesting-v3-phase-5-multi-sheet-allocation`
- Architecture source: ADR-010, Phase 5
- Implementation note: the multi-sheet allocator was implemented ahead of the formal phase gate during the Phase 2/3 work. This phase audits and closes that already-integrated capability; it must not create a second allocator.

## Product invariants

- Use the user-defined sheet width and height; defaults remain 600 × 900 mm.
- Expand each imported file quantity into independent in-memory part instances. Never modify the source DXF to duplicate parts.
- Allocate to another sheet only when the current sheets cannot accept the next part within the configured bounded search.
- Preserve stable source identity and quantity-instance identity through placement and export manifest.
- Every requested instance must be placed or reported as unplaced with a stable reason.
- Report sheet count, per-sheet part count, usable area, material area, waste area, and waste percentage.
- Never place any part inside another part's hole/internal void.
- Keep cancellation cooperative and candidate evaluation bounded.
- A partial layout must never be represented as a complete layout or exported as a verified complete job.

## Existing implementation and evidence

1. [x] Deterministic `nest_parts_multi_sheet` allocator exists in `engine/lasercalc_engine/nesting/placement_engine.py`.
2. [x] User-defined sheet dimensions, edge margin, spacing, and rotation step are passed into the allocator.
3. [x] Additional sheets are created only when no valid candidate fits on existing sheets.
4. [x] Oversized parts are returned as explicit unplaced parts; no empty sheet is emitted for an oversized first part.
5. [x] Per-sheet usable/material/waste area and aggregate candidate evaluations are returned.
6. [x] Each placement uses the shared collision and sheet-boundary validator; internal voids remain forbidden placement regions.
7. [x] Optimizer ordering preserves original part identity and remaps unplaced part indices to the original input order.
8. [x] Python regression tests cover one-sheet packing, automatic overflow to three sheets, oversized parts, deterministic repeatability, bounded search, cancellation, and optimizer source identity in `tests/engine/test_nesting_placement_engine.py`.
9. [x] Desktop E2E covers quantity expansion (2 + 1 instances), automatic two-sheet allocation, two live sheet previews, one DXF per produced sheet, and a manifest that accounts for all three part instances in `tests/e2e/nesting-workflow.spec.mjs`.
10. [x] Phase 3 CI run `52979769092` passed the Windows WebView2 E2E workflow and verified the multi-DXF / quantity / multi-sheet / export flow.

## Phase 5 close-out checks

- [x] No separate or third-party nesting engine introduced.
- [x] No hole nesting; voids remain occupied/forbidden.
- [x] Quantity expansion stays in memory and source files remain immutable.
- [x] Unplaced instances and incomplete layouts remain explicit.
- [x] Output manifest maps all placed instances to source identity and sheet.
- [x] Re-run the full current-branch CI matrix; run `52997398796` passed all four jobs, including Windows WebView2 E2E, Rust core, frontend/Python contracts, and dependency audit.
- [ ] Review real workshop DXFs for unusual part sizes and highly concave outlines during Phase 8 qualification.

## Final verification snapshot

- Current Phase 5 branch CI run [`52997398796`](https://github.com/opaammss-commits/laser1/actions/runs/52997398796) completed successfully across all four jobs.
- Windows WebView2 E2E passed, including the multi-file quantity expansion, automatic multi-sheet allocation, sheet previews, one DXF per sheet, and manifest provenance.
- Rust core/sidecar integration, Python/frontend contracts, and dependency vulnerability audit all passed.
- Phase 5 is complete as an implementation and CI-verified phase. Real workshop DXF qualification remains in Phase 8.

## Known follow-up gates (not Phase 5 blockers)

- Mixed Cut / Engrave / Score operation mapping, open-path ownership, and mixed-operation export belong to the later DXF export-fidelity gate. The current all-closed-contours-are-cut confirmation must remain until explicit mapping replaces it.
- Real-world DXF corpus qualification and performance profiling remain in Phase 8.
- No merge to `main` or `integration` without explicit user approval.
