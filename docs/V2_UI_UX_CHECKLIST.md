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
- [x] Add focus trapping, initial focus placement, Escape handling, outside-click dismissal, and focus restoration to the shared modal component.
- [x] Add accessible dialog title/description relationships, visible keyboard focus styling to modal controls, and body-scroll locking while a modal is open.
- [x] Add a consistent global `:focus-visible` indicator for keyboard-operable controls and expose the mobile menu button as opening a dialog.
- [x] Migrate inventory material and stock-movement forms from custom overlays to the shared accessible modal.
- [x] Add explicit accessible names to inventory icon-only actions and associate every inventory form label with its input.
- [x] Add alert/status semantics to inventory errors and loading feedback.
- [ ] Complete a full interaction-state review of every remaining screen.
- [ ] Complete visual review on Windows/WebView2.

## Interaction-state review — completed increment
- Shared `ConfirmDialog` now supports async actions, disables repeat submission and dismissal while work is pending, and keeps the dialog open with an accessible error message if the action fails.
- Customer deletion now awaits the persistent archive operation and propagates failures to the dialog.
- Product and inventory archive actions now close their confirmation only after successful completion.
- Machine deletion now awaits the delete operation before closing its confirmation.
- Existing finance and orders views already expose loading/error feedback and retry affordances; products and inventory expose loading/empty/error states.
- This is a source-level review only; runtime interaction tests are still pending.

## Keyboard and dialog accessibility — completed increment
- The shared modal now moves focus into the dialog on open, keeps Tab/Shift+Tab navigation inside, redirects stray focus back into the dialog, handles Escape, and restores focus to the previously active element when closed.
- Dialog headings and optional descriptions are connected with `aria-labelledby` and `aria-describedby`; the dialog is explicitly named and modal.
- Inventory forms now use the shared modal behavior instead of independent overlay markup. Closing is blocked while a save or movement request is pending.
- Inventory search and icon-only row actions have accessible names; fields have explicit label associations; validation errors are announced with `role=alert`.
- This increment has been reviewed at source level. Browser/keyboard runtime validation and Windows WebView2 checks remain pending because no CI run was produced.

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
- Latest UI commits include asynchronous confirmation and shared keyboard-accessible modal improvements; see the current branch head for the exact SHA.
- Draft PR #20 remains open and unmerged.
- No changes were made to `main`, backend, DXF engine, persistence, or release packaging.


## Responsive and RTL final-review increment — source changes completed
- [x] Correct the customer-history drawer placement for the repository's document-level RTL direction; it now opens from the right-hand side.
- [x] Give the customer-history drawer the same keyboard focus containment, initial focus, Escape dismissal, focus restoration, and background-scroll locking expected from a modal dialog.
- [x] Prevent the application main flex child from forcing a wider-than-viewport layout by explicitly allowing it to shrink with `min-w-0`.
- [x] Stack machine profile dimension/power inputs on narrow screens and restore multi-column layout at the small breakpoint.
- [x] Stack finance transaction amount/date inputs on narrow screens.
- [x] Stack customer summary cards inside the narrow-screen drawer.
- [x] Keep the mobile header's quick-DXF action within narrow widths by switching to an icon-only, accessibly named control below the small breakpoint.
- [x] Add dashboard loading, retryable error, and accessible status feedback for the financial and inventory data it aggregates.
- [x] Add customer-list loading, retryable error, and accessible status feedback using the existing persistent customer/order loader.
- [x] Add machine-profile loading and retryable error feedback so a failed profile read is not shown as a genuinely empty machine list.
- [ ] Verify these changes in a browser at mobile/tablet/desktop viewport sizes and in Windows WebView2; source inspection is not a substitute for runtime validation.

## Next actionable task
Complete the remaining source-level visual review, then obtain successful CI and Windows/WebView2 keyboard/responsive smoke tests before marking the UI stage verified.
