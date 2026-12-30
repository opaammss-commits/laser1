# LaserCalc V2 — UI/UX Workstream Checklist

Base: `integration/first-complete-release`
Work branch: `feature/v2-ui-ux`
Scope owner: UI/UX workstream only. Backend, DXF engine, persistence, and release QA remain owned by their respective workstreams.

## Baseline audit
- [x] Confirm the active repository and integration branch.
- [x] Confirm `src/main.tsx` mounts the laser2 application.
- [x] Confirm the current navigation and route model.
- [x] Confirm existing operational screens: dashboard, DXF, orders, products, machines, customers, inventory, finance.
- [x] Confirm the current navigation has no Nesting or DENAVAND Connection destinations.
- [ ] Verify all UI states against a successful CI run (not available yet; current CI only triggers on PRs targeting main).

## V2 UI/UX implementation
- [x] Add a dedicated Nesting workspace entry and honest unavailable screen.
- [ ] Design Nesting import, sheet settings, rotation, spacing/margin, optimization status, live best-layout preview, validation, and per-sheet export states.
- [ ] Wire Nesting controls to the real engine contract when its owner publishes the API; show an honest unavailable state until then.
- [x] Add a separate `اتصال به DENAVAND` navigation module with honest disconnected state.
- [ ] Design pairing, URL, connection/authorization health, sync dashboard, sync history, errors, retry, and device status.
- [ ] Keep all connection states honest; never show mock success or pretend synchronization.
- [x] Preserve RTL, Persian copy, dark/light theme tokens, and existing navigation behavior in the new screens.
- [ ] Review loading, empty, error, confirmation, and destructive-action states across existing screens.
- [ ] Review visual consistency, spacing, typography, contrast, and keyboard focus across all screens.

## Verification
- [ ] TypeScript/lint (not run: this environment cannot reach GitHub/npm registry).
- [ ] Frontend tests (not run).
- [ ] UI interaction tests for new navigation and workspaces.
- [ ] Regression checks for existing navigation and theme behavior.
- [ ] Review on Windows/WebView2 when a test environment is available.

## Current findings
- The integration PR #18 is Draft and explicitly says Nesting is not included.
- `NavSection` currently contains eight sections and has no Nesting or DENAVAND Connection section.
- `Sidebar` currently exposes the existing management sections only.
- `App` currently renders the existing eight workspaces only.
- No real Nesting or DENAVAND API contract has yet been verified in this UI audit. The UI must not simulate successful engine or network operations.

## Delivered in this UI stage
- [x] Navigation types, Sidebar entries, Header titles, and App workspace mounting are implemented.
- [x] All six integration files were re-fetched and the wiring was verified from the feature branch.
- [x] Draft PR #20 opened against `integration/first-complete-release`; no merge to `main`.
- [ ] Automated lint/build/tests remain pending; no CI success is claimed.

## Next actionable task
Run TypeScript/build and regression tests in a connected CI environment. Then refine the two workspaces against the real Nesting and DENAVAND API contracts supplied by their owning workstreams.
