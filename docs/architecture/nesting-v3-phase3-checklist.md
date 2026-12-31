# LaserCalc V3 Nesting — Phase 3 Export and Desktop Integration

- Status: Implementation complete; final Windows/WebView2 CI verification in progress
- Base: `qa/nesting-v3-phase-2-placement-foundation`
- Work branch: `qa/nesting-v3-phase-3-export-integration`
- Scope: verified per-sheet DXF output, manifest/provenance, versioned sidecar RPC job, trusted Tauri file access, and a functional Nesting workspace.

## Non-negotiable product rules

- Keep the Phase 0–2 engine as the single LaserCalc-owned geometry and placement core.
- Never place a part inside another part's hole or enclosed void.
- Never modify or overwrite source DXF files.
- Export exactly one DXF per produced sheet, plus a manifest.
- Export mode is explicit: preserve source layer names and effective BYLAYER/entity colors where resolvable, or use an explicit standardized layer map.
- The operator must explicitly confirm that every closed contour in the selected DXFs is a cut path; engraving/score operations are never guessed from layer names. Open paths block the current nesting workflow.
- Never infer cut/engrave operations from layer names without user-confirmed mapping.
- Every output must be re-imported and validated before it is reported as successful.
- Export cancellation between sheets must clean up all partially published files. A failed export must not discard a valid layout preview.
- All filesystem access remains in the trusted Tauri/Rust layer; the renderer never supplies arbitrary filesystem paths to Python.
- Keep the existing framed JSON-RPC 2.0 sidecar protocol. No second service or protocol.
- No merge to main/integration without explicit user approval.

## Work sequence

1. [x] Create Phase 3 branch from the validated Phase 2 head.
2. [x] Preserve source filename, entity layer, and explicit color provenance through import/grouping.
3. [x] Implement deterministic one-DXF-per-sheet export in millimeters.
4. [x] Implement preserve-source-layer/color and explicit standardized-layer export modes for the currently supported cut contours.
5. [x] Add export manifest with sheet and source-entity provenance.
6. [x] Re-open every generated DXF and verify units, closed geometry, entity counts, coordinates, and bounds before publication; retain effective BYLAYER color provenance.
7. [x] Refuse partial layouts and refuse to overwrite existing deterministic output names.
8. [x] Add export/re-import regression tests to CI.
9. [x] Add strict versioned `nesting.run` RPC request validation, explicit all-contours-are-cut confirmation, bounded inputs, and structured result serialization (`nesting-rpc-v1` / `nesting-result-v1`).
10. [x] Add cooperative cancellation during placement and between sheet exports, stage progress notifications, terminal job results, and Rust-side notification buffering.
11. [x] Add trusted native multi-file and output-folder selection with opaque Rust-issued tokens; the renderer never sends filesystem paths. Debug-only E2E fixture injection is excluded from release builds.
12. [x] Connect the Nesting workspace to real file import, per-file quantities/unit overrides, sheet settings, run/cancel, progress, SVG sheet previews, per-sheet statistics, and both export modes.
13. [x] Add Python sidecar RPC integration tests and Windows WebView2 E2E coverage for multiple DXFs, quantity expansion, automatic multi-sheet allocation, live previews, one DXF per sheet, and manifest validation.

## Export implementation boundary

- The current export slice writes validated outer contours and their internal void contours as closed millimeter LWPOLYLINE entities. The operator must confirm all closed contours are cut paths; mixed engraving/score layers are not classified automatically, and open paths block nesting.
- Internal voids are retained as cut geometry in the exported part but remain forbidden placement regions during nesting.
- Source layer names and effective BYLAYER/entity ACI/true-color values are preserved where resolvable; BYBLOCK inheritance is not yet interpreted.
- Standardized export currently supports an explicit `cut` layer mapping only. Engraving/score operation association is a separate required follow-up and must not be silently guessed.
- The manifest links each output sheet to source filename, source entity handle/index, block instance path, rotation, translation, and contour count.
- Export uses no-overwrite publication, cooperative cancellation between sheet files, and cleans up files created by a failed/cancelled export transaction. A layout result remains available if export is refused or fails.

## Validation gates

- Python export/re-import regression tests pass on Linux and Windows.
- Rust sidecar integration and dependency security audit remain green.
- Full Windows WebView2 CI passes after RPC and UI wiring.
- Output DXFs are independently reopened and verified before the UI enables the export-complete state.
- No unverified result is represented as a completed job.

## Final verification snapshot

- Python sidecar RPC, DXF metadata, nesting placement, export/re-import, and frontend TypeScript build: passed in CI run `52977758654`.
- Windows Rust compilation, bundled sidecar integration, security audit, and WebView2 UI workflow are still running in that CI run.
- The E2E test uses debug-build-only fixture environment variables. Release builds always use the native Tauri file and folder dialogs.
- Phase 3 must not be marked fully accepted until all Windows jobs, including the real multi-sheet WebView2 workflow and runtime metadata capture, pass.
