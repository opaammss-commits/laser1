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
- [ ] Verify all UI states against the latest successful CI run on the integration branch.

## V2 UI/UX implementation
- [ ] Add a dedicated Nesting workspace entry and screen, without faking engine execution.
- [ ] Design Nesting import, sheet settings, rotation, spacing/margin, optimization status, live best-layout preview, validation, and per-sheet export states.
- [ ] Wire Nesting controls to the real engine contract when its owner publishes the API; show an honest unavailable state until then.
- [ ] Add a separate `اتصال به DENAVAND` navigation module.
- [ ] Design pairing, URL, connection/authorization health, sync dashboard, sync history, errors, retry, and device status.
- [ ] Keep all connection states honest; never show mock success or pretend synchronization.
- [ ] Preserve RTL, Persian copy, dark/light themes, keyboard access, responsive desktop layout, and existing navigation behavior.
- [ ] Review loading, empty, error, confirmation, and destructive-action states across existing screens.
- [ ] Review visual consistency, spacing, typography, contrast, and keyboard focus across all screens.

## Verification
- [ ] TypeScript/lint.
- [ ] Frontend tests.
- [ ] UI interaction tests for new navigation and workspaces.
- [ ] Regression checks for existing navigation and theme behavior.
- [ ] Review on Windows/WebView2 when a test environment is available.

## Current findings
- The integration PR #18 is Draft and explicitly says Nesting is not included.
- `NavSection` currently contains eight sections and has no Nesting or DENAVAND Connection section.
- `Sidebar` currently exposes the existing management sections only.
- `App` currently renders the existing eight workspaces only.
- No real Nesting or DENAVAND API contract has yet been verified in this UI audit. The UI must not simulate successful engine or network operations.

## Next actionable task
Implement the two dedicated navigation destinations and their truthful initial workspace states, then connect them to verified backend contracts when available.
