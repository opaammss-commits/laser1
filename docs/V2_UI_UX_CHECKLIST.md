# LaserCalc V2 — UI/UX Workstream Checklist

Base: `integration/first-complete-release`
Work branch: `feature/v2-ui-ux`
Scope owner: UI/UX workstream only. Backend, DXF engine, persistence, and release QA remain owned by their respective workstreams.

## Baseline audit
- [x] Confirm the active repository and integration branch.
- [x] Confirm `src/main.tsx` mounts the laser2 application.
- [x] Confirm the current navigation and route model.
- [x] Confirm existing operational screens: dashboard, DXF, orders, products, machines, customers, inventory, finance.
- [x] Confirm the current navigation has no Nesting or DENAVAND Connection destinations before this work.
- [x] Confirm the DXF engine implementation is maintained in a separate workstream.
- [x] Search available branches and PRs for Nesting and DENAVAND service contracts; neither real contract was available to this UI branch.
- [ ] Verify all UI states against a successful CI run.

## V2 UI/UX implementation
### Nesting workspace
- [x] Add a dedicated Nesting workspace entry and mount it in the app.
- [x] Design multi-file DXF import state without pretending files were imported.
- [x] Show editable-in-design sheet configuration: 600 × 900 mm default sheet.
- [x] Show 0.1 mm default part spacing and 1 mm default sheet margin.
- [x] Show rotation configuration as unavailable until the engine contract is connected.
- [x] Add explicit optimization, preview, validation, sheet statistics, and per-sheet DXF export states.
- [x] Keep every engine-dependent action disabled; no fake placement, validation, or export result.
- [ ] Connect the UI to the real Nesting engine contract when its owner publishes the API.

### DENAVAND connection workspace
- [x] Add a separate `اتصال به DENAVAND` navigation module.
- [x] Design site URL and device-pairing-code fields without inventing a service URL or credentials.
- [x] Add disconnected, device identity, authorization, and connection-health status areas.
- [x] Add sync sections for orders, products/inventory, and financial reports.
- [x] Add sync history, errors, and retry empty states.
- [x] Keep connection, authorization, sync, and retry controls disabled until the real API contract exists.
- [ ] Connect the UI to the verified DENAVAND API, pairing, authorization, and sync contract.

### Shared UI quality
- [x] Preserve RTL Persian copy and existing dark/light theme tokens in both new workspaces.
- [x] Use responsive grid layouts for the new workspaces.
- [x] Add semantic section labels and status regions for assistive technologies.
- [x] Review loading, empty, and error states in the finance, orders, products, and inventory workspaces.
- [x] Fix asynchronous destructive confirmations for customers, products, inventory materials, and machine profiles: dialogs now wait for completion, prevent duplicate submits, and display failures without silently closing.
- [ ] Complete a full interaction-state review of every remaining screen.
- [ ] Complete keyboard and visual review on Windows/WebView2.

## Interaction-state review — completed increment
- Shared `ConfirmDialog` now supports async actions, disables repeat submission and dismissal while work is pending, and keeps the dialog open with an accessible error message if the action fails.
- Customer deletion now awaits the persistent archive operation and propagates failures to the dialog.
- Product and inventory archive actions now close their confirmation only after successful completion.
- Machine deletion now awaits the delete operation before closing its confirmation.
- Existing finance and orders views already expose loading/error feedback and retry affordances; products and inventory expose loading/empty/error states.
- This is a source-level review only; runtime interaction tests are still pending.

## Verification
- [ ] TypeScript/lint.
- [ ] Frontend tests.
- [ ] UI interaction tests for new navigation and workspaces.
- [ ] Regression checks for existing navigation and theme behavior.
- [ ] Windows/WebView2 smoke test.

## CI/access findings
- The CI workflow has push triggers for `main`, `qa/**`, and `integration/first-complete-release`.
- Its pull-request triggers target `main` and `feature/dxf-import-foundation`, not `integration/first-complete-release`.
- The current UI PR targets the integration branch, so no pull-request run was found for the UI commits.
- GitHub Actions returned no push or pull-request runs for the latest UI commit.
- Do not claim lint, build, tests, or WebView2 validation passed. A connected runner is still required.

## Current branch/PR state
- Branch: `feature/v2-ui-ux`.
- Latest UI commits include the asynchronous confirmation fix; see the current branch head for the exact SHA.
- Draft PR #20 remains open and unmerged.
- No changes were made to `main`, backend, DXF engine, persistence, or release packaging.

## Next actionable task
Run the repository CI against the updated UI branch through the existing `qa/**` push trigger, then resolve any actual lint/build/test failures before marking the UI stage verified.
