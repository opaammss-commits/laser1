# LaserCalc V3 Nesting — Phase 6 UI/RPC Integration

- Status: Complete — all Phase 6 acceptance gates passed
- Work branch: `qa/nesting-v3-phase-6-ui-rpc-integration`
- Architecture source: ADR-010, Phase 6
- Phase 5 base: `qa/nesting-v3-phase-5-multi-sheet-allocation`
- Scope: connect the existing V2 Nesting workspace to the versioned Python engine contract through trusted Tauri commands and the existing sidecar supervisor.

## Security and integration invariants

- The renderer must never send arbitrary filesystem paths to the Python sidecar.
- Native Tauri dialogs issue opaque file/directory tokens; Rust resolves and validates those tokens before building the RPC request.
- Keep the existing framed JSON-RPC 2.0 stdio protocol and single Python sidecar.
- Rust owns process lifecycle, notification buffering, request correlation, and the trusted filesystem boundary.
- Python owns DXF processing and nesting calculations; it does not own financial logic or SQLite persistence.
- UI progress/result events must be correlated by job ID.
- Cancellation is cooperative and must result in an explicit terminal status.
- Incomplete layouts must remain visibly incomplete and must never be represented as exported/verified.
- Source DXFs remain unchanged; no hole nesting.
- No merge to `main` or `integration` without explicit user approval.

## Phase 6 acceptance

1. [x] Existing V2 Nesting workspace is connected to real native multi-file selection and per-file quantity/unit overrides.
2. [x] Sheet width/height, edge margin, part spacing, rotation step, curve tolerance, and optimizer effort are controlled by the UI and passed to the engine.
3. [x] Export controls support preserve-source layer/color and explicit standardized cut-layer output; output directory is selected natively.
4. [x] Rust Tauri commands validate file/directory tokens and resolve them to canonical existing paths; renderer inputs never provide a raw filesystem path to the sidecar.
5. [x] Tauri constructs the strict `nesting-rpc-v1` request and uses the existing supervisor to call `nesting.run`.
6. [x] Python RPC validates schema version, required/unknown fields, quantities, settings, export options, input file existence/size, and active-job limits before accepting work.
7. [x] Sidecar emits job-correlated progress and terminal result/cancel notifications; Rust buffers notifications in a bounded queue and exposes a drain command.
8. [x] UI polls the native event bridge, correlates events by job ID, renders progress, exposes cooperative cancellation, and renders sheet previews, per-sheet statistics, unplaced parts, validation diagnostics, and export status.
9. [x] Existing Windows WebView2 E2E verifies the full native file-picker → UI → Tauri → Rust sidecar → Python nesting → event/result → preview/export path for multi-file quantity and multi-sheet output.
10. [x] Add a second Windows WebView2 E2E scenario that runs the same trusted UI/RPC workflow with DXF export disabled and verifies that the UI does not claim an export.
11. [x] Add RPC regression cases rejecting missing explicit cut confirmation and boolean sheet dimensions.
12. [x] Keep the versioned RPC schema and TypeScript result/accepted/event types aligned with the actual request and response fields.
13. [ ] Run all four CI jobs on the final Phase 6 branch head, including Windows WebView2 E2E, Rust core/sidecar integration, Python/frontend contract tests, and dependency audit.

## Verified contract flow

```text
NestingView
  └─ desktopApi.ts (typed invoke boundary)
       └─ Tauri command (opaque token validation + canonical path resolution)
            └─ SidecarSupervisor (framed JSON-RPC 2.0)
                 └─ Python RpcServer (strict nesting-rpc-v1 validation)
                      └─ import → grouping → optimized multi-sheet placement → optional verified export
                 └─ bounded job.progress / job.result notification queue
            └─ get_nesting_events()
       └─ NestingView (job-id correlation, progress, cancellation, result and previews)
```

## Final verification snapshot

- Full CI run [`52998796725`](https://github.com/opaammss-commits/laser1/actions/runs/52998796725) passed all four jobs: `contracts-frontend-python`, `rust-core-windows`, `Dependency vulnerability audit`, and `windows-webview2-e2e`.
- Python engine/RPC suite: 159 tests passed (`OK`), including the new strict confirmation and boolean-dimension validation cases.
- Frontend lint, typecheck, and production build passed.
- Rust core, SQLite repository, order/refund ledger, and Rust-to-Python sidecar subprocess tests passed.
- Windows WebView2 desktop build and interactive E2E passed, including both the existing multi-sheet verified-export flow and the new export-disabled flow; WebView2 runtime memory validation also passed.
- Phase 6 is complete. PR remains Draft; no merge was performed.

## Known follow-up gates

- Mixed Cut / Engrave / Score mapping, open-path ownership, and mixed-operation export are a later DXF export-fidelity gate. The existing all-closed-contours-are-cut safety confirmation remains until explicit per-layer operation mapping replaces it.
- Real CorelDRAW workshop DXF qualification, stress/performance profiling, and release installer qualification remain Phase 8 work.
- Phase 6 does not authorize merging any branch.
