# LaserCalc UI Integration — Technical Audit and Execution Plan

## Scope and safety

- Target repository: `opaammss-commits/laser1`.
- UI source repository: `opaammss-commits/laser2`.
- Integration branch: `feature/laser2-ui-integration`, created from `laser1/main`.
- Do not merge or modify `main` without explicit approval.
- Keep the existing Tauri, Rust, SQLite, Python sidecar, offline WebView2 and NSIS release infrastructure.
- Do not add DXF editing or automatic nesting. DXF is read-only; nesting remains external.

## Audit snapshot

### laser1 (target / existing desktop foundation)

- React + TypeScript + Vite frontend; Tauri 2 desktop shell.
- Existing frontend is currently a Phase 0 technical foundation UI (overview, 20k benchmark, money verifier, settings), not the six operational screens.
- Rust Tauri commands currently expose bootstrap configuration persistence, Rial-to-Toman conversion, and sidecar ping/status.
- SQLite schema is currently migration version 1 and stores bootstrap configuration only.
- Python sidecar currently advertises `engine.ping`, `job.demo`, and `job.cancel`; it does not yet expose a production DXF analysis method or business-data methods.
- Existing finance core uses integer Rial values and must remain authoritative; UI must not introduce floating-point money persistence.
- Tauri security/CSP, data-root behavior, sidecar supervision, and offline installer configuration must be preserved.

### laser2 (UI source)

- React + TypeScript + Vite + Tailwind CSS v4; same React/Vite generation family as target.
- Contains the dashboard, DXF, orders, machines, customers, inventory and finance screens, layout components, shared UI components, types, formatters and mock data.
- Its current app state and CRUD handlers are in-memory React state initialized from mock data.
- DXF upload currently validates the filename extension and displays a sample DXF instead of parsing the uploaded file. DXF path lengths and geometry are sample values.
- Finance charts/reports and dashboard summaries are calculated from mock/in-memory transactions.
- The screen components are useful as a UI source, but their callbacks and data models are not production persistence contracts.

## Integration architecture

1. Preserve `laser1` as the only shipping application and integration target.
2. Port the visual layer and screen components from `laser2` into `laser1`; do not copy its mock-data assumptions into production services.
3. Introduce typed frontend service/adapters for Tauri commands. Components should consume typed data and async actions, not call Tauri directly.
4. Implement backend domain commands and versioned SQLite migrations before enabling operational CRUD.
5. Keep authoritative money calculations and storage in Rust integer Rial; convert only at presentation boundaries.
6. Implement real DXF analysis through the existing Python sidecar protocol. Return validated geometry summaries and layer/path metrics; the frontend viewer remains read-only.
7. Replace mock data with repository-backed loading and mutations module by module. Show explicit loading, empty, and error states.
8. Keep the existing Tauri app identifier, window settings, CSP, offline WebView2 packaging and release workflow unless a tested requirement forces a change.

## Work sequence and acceptance gates

### Gate 0 — Baseline and compatibility
- [x] Inspect both repository structures and key entry points.
- [x] Create isolated integration branch from target main.
- [x] Record architecture and known gaps in this document.
- [ ] Run baseline frontend checks and CI on the integration branch.
- [ ] Confirm package/dependency and CSS compatibility before porting.

### Gate 1 — UI port
- [ ] Port laser2 layout, screen components, shared UI, types and styling.
- [ ] Keep mock data isolated to development/demo fixtures only.
- [ ] Verify TypeScript and production build.
- [ ] Verify responsive RTL layout and dark/light themes.
- [ ] Do not represent mock-backed screens as production-ready.

### Gate 2 — DXF workflow
- [ ] Define and test the sidecar DXF analysis request/response contract.
- [ ] Parse real uploaded DXF files; reject unsupported/corrupt files with clear errors.
- [ ] Return drawing bounds, units, entity counts, layer summaries and approximate path lengths.
- [ ] Render actual geometry in the read-only viewer with pan/zoom/fit and layer visibility.
- [ ] Calculate estimated time from user-selected speed and price from user-entered price per meter.
- [ ] No nesting and no CAD editing.

### Gate 3 — Machines and materials
- [ ] Add versioned SQLite schema and Rust repository methods.
- [ ] Implement machine profile CRUD and default-machine rules.
- [ ] Implement material, stock receipt, consumption, remnant and waste records.
- [ ] Add validation and transactional inventory updates.

### Gate 4 — Customers and orders
- [ ] Implement customer CRUD and customer history.
- [ ] Implement manual order creation, oldest-first sorting and unique order numbers.
- [ ] Implement order status transitions and duplicate prevention.
- [ ] Implement partial payments and outstanding balances with integer Rial storage.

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
