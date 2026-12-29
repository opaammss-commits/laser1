# LaserCalc UI Integration — Technical Audit and Execution Plan

## Scope and safety

- Target repository: `opaammss-commits/laser1`.
- UI source repository: `opaammss-commits/laser2`.
- Integration branch: `feature/laser2-ui-integration`, stacked on `feature/dxf-import-foundation`.
- PR #3 (`feature/dxf-import-foundation`) remains a draft and is not merged into main. This integration branch is based on its current head so the completed DXF/profile work is retained.
- Do not merge or modify `main` without explicit approval.
- Keep the existing Tauri, Rust, SQLite, Python sidecar, offline WebView2 and NSIS release infrastructure.
- Do not add DXF editing or automatic nesting. DXF is read-only; nesting remains external.

## Audit snapshot

### laser1 (target / existing desktop foundation)

- React + TypeScript + Vite frontend; Tauri 2 desktop shell.
- Current integration base includes PR #3's real DXF analysis, vector/raster time-estimation sidecar methods, Rust/Tauri bridge, read-only analysis workspace, and persistent machine/material profiles (SQLite schema v2).
- The older main branch alone does not contain those changes; use the integration branch/PR #3 head as the working baseline.
- Existing frontend still contains the Phase 0 technical foundation UI (overview, 20k benchmark, money verifier, settings), not the six operational screens.
- Persistent machine/material profiles exist in PR #3. A separate draft PR #5 (`feature/business-domain-foundation`) now adds SQLite customer/material CRUD and inventory movement foundations (schema v3); it is not part of this UI branch yet. Order CRUD, order-item persistence, order status commands and payment commands are still missing from that backend branch. Full workshop inventory operations (remnants/waste) are also incomplete.
- Rust finance core uses integer Rial values and must remain authoritative; UI must not introduce floating-point money persistence.
- Tauri security/CSP, data-root behavior, sidecar supervision, versioned SQLite migrations, and offline installer configuration must be preserved.

### laser2 (UI source)

- React + TypeScript + Vite + Tailwind CSS v4; same React/Vite generation family as target.
- Contains the dashboard, DXF, orders, machines, customers, inventory and finance screens, layout components, shared UI components, types, formatters and mock data.
- Its current app state and CRUD handlers are in-memory React state initialized from mock data.
- DXF upload currently validates the filename extension and displays a sample DXF instead of parsing the uploaded file. DXF path lengths and geometry are sample values. The target's PR #3 DXF analysis must replace this behavior.
- Finance charts/reports and dashboard summaries are calculated from mock/in-memory transactions.
- The screen components are useful as a UI source, but their callbacks and data models are not production persistence contracts.

## Integration architecture

1. Preserve `laser1` as the only shipping application and integration target.
2. Port the visual layer and screen components from `laser2` into `laser1`; do not copy its mock-data assumptions into production services.
3. Introduce typed frontend service/adapters for Tauri commands. Components should consume typed data and async actions, not call Tauri directly.
4. Extend the existing versioned SQLite repository and Rust Tauri commands for business domains before enabling operational CRUD.
5. Keep authoritative money calculations and storage in Rust integer Rial; convert only at presentation boundaries.
6. Reuse PR #3's real DXF analysis and time-estimation contract. Adapt the laser2 DXF screen to it; do not build a parallel DXF engine.
7. Replace mock data with repository-backed loading and mutations module by module. Show explicit loading, empty, and error states.
8. Keep the existing Tauri app identifier, window settings, CSP, offline WebView2 packaging and release workflow unless a tested requirement forces a change.

## Work sequence and acceptance gates

### Gate 0 — Baseline and compatibility
- [x] Inspect both repository structures and key entry points.
- [x] Create isolated integration branch stacked on the current DXF foundation PR.
- [x] Record architecture and known gaps in this document.
- [x] Add CI trigger coverage for the stacked integration PR; Linux frontend/contracts/Python checks passed on the first run (Windows jobs still running).
- [ ] Confirm package/dependency and CSS compatibility before porting.

### Gate 1 — UI port
- [x] Import all 22 laser2 source files under `src/laser2-ui/` as an isolated migration source; active app entry point remains unchanged.
- [ ] Refactor imported mock state into demo-only fixtures and typed backend adapters before activating the new app shell.
- [ ] Verify TypeScript and production build.
- [ ] Verify responsive RTL layout and dark/light themes.
- [ ] Do not represent mock-backed screens as production-ready.

### Gate 2 — DXF workflow integration
- [x] Real DXF analysis and vector/raster time-estimation engine exists in PR #3.
- [x] Persistent machine/material profiles and profile-to-estimator mapping exist in PR #3.
- [x] Replace laser2's sample-file fallback with laser1's existing backend-connected DXF analysis screen; remove fabricated sample geometry and mock DXF calculations from the imported screen.
- [ ] Render actual geometry/measurements from the target engine in the read-only viewer.
- [ ] Connect user-entered price-per-meter to the real analyzed path length.
- [ ] Verify units, layer mapping, unsupported entities and real workshop DXF fixtures.
- [ ] No nesting and no CAD editing.

### Gate 3 — Machines and materials
- [x] Persistent machine/material profile CRUD exists in PR #3.
- [ ] Adapt laser2 machine/material forms to the existing persistent profile commands.
- [ ] Add stock receipts, consumption, remnants and waste records.
- [ ] Add validation and transactional inventory updates.

### Gate 4 — Customers and orders
- [ ] Integrate the customer repository commands from draft PR #5 only after its branch is included in the UI integration baseline; map `full_name`/optional `phone` to the UI model without inventing fields.
- [ ] Implement order and order-item repository APIs in a separate backend change: manual order creation, oldest-first listing and server-generated unique order numbers.
- [ ] Implement validated order status transitions and idempotent completion/inventory consumption.
- [ ] Implement append-only partial payments and derive outstanding balances from integer-Rial ledger rows.
- [ ] Connect `OrdersView` only after the required order/payment Tauri commands exist; remove mock state and disable unsupported DENAVAND import action until a real integration exists.

### Gate 5 — Finance and dashboard
- [ ] Implement income/expense records and order-linked payments.
- [ ] Calculate order profitability from persisted costs and payments.
- [ ] Replace mock reports and dashboard KPIs with repository-backed aggregates.
- [ ] Add export only after data correctness is covered by tests.

### Gate 6 — Release validation
- [ ] Unit and integration tests for migrations, repository, commands, DXF and money.
- [ ] Frontend lint/build and full CI.
- [ ] Windows desktop smoke test with real DXF files and persistent data.
- [ ] Verify offline installer and clean-machine installation.
- [ ] Publish a draft PR for review; do not merge without approval.

## Important implementation rule

A screen is not complete merely because it renders or its buttons update React state. It is complete only when its data is loaded from the persistent repository, mutations survive application restart, validation is enforced by the backend, and automated tests cover the behavior.


### Latest implementation note — DXF screen adapter

- The imported laser2 DXF screen now delegates to `src/components/DxfAnalysisView.tsx`, which uses the existing Tauri commands, persistent machine/material profiles, real DXF analysis and vector-time estimation.
- The sample DXF picker, fabricated geometry fallback, and client-only path/time/price calculations were removed from this screen.
- The old laser2 inventory/order callbacks are not wired into this adapter; those modules remain mock-backed and must not be treated as production workflows.


### Backend dependency audit — order integration (2026-12-29)

- Draft PR #5 (`feature/business-domain-foundation`) is a separate branch based on `main`; PR #4 does not currently contain its customer/material command work. Do not import calls to those commands into the UI branch until the backend branch is deliberately incorporated.
- PR #5 currently exposes customer CRUD and material/inventory movement commands, and has schema tables for orders, order items and payments. Table existence alone is not an order API: repository methods and Tauri commands for order CRUD/status transitions/payments are not implemented yet.
- The next safe order of work is: finish and test order/payment repository APIs on the business-domain backend branch, then connect the imported UI through typed `desktopApi` adapters. Until then, keep the operational laser2 screens isolated and do not activate their mock-backed state.
- No changes to Rust finance core, SQLite monetary representation, `main`, or merge state were made during this audit.
