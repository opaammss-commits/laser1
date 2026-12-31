# LaserCalc V3 Nesting — Phase 3 Export and Desktop Integration

- Status: In progress
- Base: `qa/nesting-v3-phase-2-placement-foundation`
- Work branch: `qa/nesting-v3-phase-3-export-integration`
- Scope: verified per-sheet DXF output, manifest/provenance, versioned sidecar RPC job, trusted Tauri file access, and a functional Nesting workspace.

## Non-negotiable product rules

- Keep the Phase 0–2 engine as the single LaserCalc-owned geometry and placement core.
- Never place a part inside another part's hole or enclosed void.
- Never modify or overwrite source DXF files.
- Export exactly one DXF per produced sheet, plus a manifest.
- Export mode is explicit: preserve source layer names and explicit entity colors where available, or use an explicit standardized layer map.
- Never infer cut/engrave operations from layer names without user-confirmed mapping.
- Every output must be re-imported and validated before it is reported as successful.
- All filesystem access remains in the trusted Tauri/Rust layer; the renderer never supplies arbitrary filesystem paths to Python.
- Keep the existing framed JSON-RPC 2.0 sidecar protocol. No second service or protocol.
- No merge to main/integration without explicit user approval.

## Work sequence

1. [x] Create Phase 3 branch from the validated Phase 2 head.
2. [x] Preserve source filename, entity layer, and explicit color provenance through import/grouping.
3. [x] Implement deterministic one-DXF-per-sheet export in millimeters.
4. [x] Implement preserve-source-layer/color and explicit standardized-layer export modes for the currently supported cut contours.
5. [x] Add export manifest with sheet and source-entity provenance.
6. [x] Re-open every generated DXF and verify units, closed geometry, entity counts, coordinates, and bounds before publication.
7. [x] Refuse partial layouts and refuse to overwrite existing deterministic output names.
8. [x] Add export/re-import regression tests to CI.
9. [ ] Add strict versioned `nesting.run` RPC request validation and structured result serialization.
10. [ ] Add cooperative cancellation and stage progress notifications for nesting jobs.
11. [ ] Add trusted Tauri file-token selection and output-directory selection; do not accept renderer-supplied paths.
12. [ ] Connect the Nesting workspace to real file import, quantity editing, settings, run/cancel, progress, preview, per-sheet statistics, and export.
13. [ ] Add end-to-end desktop tests that import multiple DXFs, execute the real engine, inspect sheets, export, and re-open output files.

## Export implementation boundary

- The current export slice writes validated outer contours and their internal void contours as closed millimeter LWPOLYLINE entities.
- Internal voids are retained as cut geometry in the exported part but remain forbidden placement regions during nesting.
- Source layer names and explicit per-entity ACI/true-color values are preserved where the importer has them.
- Standardized export currently supports an explicit `cut` layer mapping only. Engraving/score operation association is a separate required follow-up and must not be silently guessed.
- The manifest links each output sheet to source filename, source entity handle/index, block instance path, rotation, translation, and contour count.
- Export uses no-overwrite publication and cleans up files created by a failed export transaction.

## Validation gates

- Python export/re-import regression tests pass on Linux and Windows.
- Rust sidecar integration and dependency security audit remain green.
- Full Windows WebView2 CI passes after RPC and UI wiring.
- Output DXFs are independently reopened and verified before the UI enables the export-complete state.
- No unverified result is represented as a completed job.
