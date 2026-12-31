# LaserCalc V3 Nesting — Phase 4 Optimization

- Status: Complete — optimizer implementation and acceptance gates passed
- Work branch: `qa/nesting-v3-phase-4-optimization`
- Verified code head: `89490697b7b76b0a32987a19542240038773afcf`
- CI run: `52986438636` (all four jobs passed)
- Follow-up documentation validation: `52988394149` (all four jobs passed)
- Scope: deterministic multi-start optimization and bounded quality/runtime controls.

## Non-negotiable constraints

- A part must never be placed inside another part's hole or internal void.
- No optimization strategy may bypass the shared collision, spacing, sheet-edge, or final-layout validators.
- Source DXFs remain immutable; exports remain separate verified artifacts.
- The engine must remain deterministic for identical inputs, settings, and budgets.
- Cancellation must be honored between optimization strategies and inside candidate search.
- Runtime and memory use must have explicit hard bounds; never claim a global optimum.

## Phase 4 work items

1. [x] Add deterministic multi-start optimization using source order, largest material area, longest side, perimeter, and compactness ordering heuristics.
2. [x] Compare candidate layouts with a stable objective: unplaced parts, sheet count, material waste, used height, then evaluation count.
3. [x] Preserve original source-part identity when a heuristic changes processing order.
4. [x] Add a total candidate-evaluation budget across all optimization strategies.
5. [x] Route the Nesting RPC through the optimizer while retaining the existing validated placement engine.
6. [x] Add deterministic optimizer regression coverage to the existing placement-engine test module.
7. [x] Add and execute an adversarial benchmark regression proving the multi-start optimizer reduces the fixture from two sheets to one.
8. [x] Expose optimization effort in the Nesting workspace (1, 3, or 5 deterministic strategies) with a five-strategy default.
9. [x] Wire optimizer effort through strict RPC validation and the versioned schema; retain progress reporting and cooperative cancellation across each strategy.
10. [x] Run full Linux, Windows, WebView2, sidecar packaging, and dependency audit CI on head `89490697b7b76b0a32987a19542240038773afcf`; all four CI jobs passed.

## Verified optimizer behavior

- At most five deterministic ordering strategies are compared.
- Each strategy calls the existing LaserCalc placement core; it does not use an external nesting engine.
- Each candidate still passes the existing independent geometric validator.
- The default aggregate budget is 2,000,000 candidate evaluations, with a hard cap of 20,000,000.
- The adversarial benchmark confirms an improvement from two sheets to one for its fixed fixture.
- This is a bounded heuristic search, not a mathematical guarantee of global optimality.
- Internal voids remain non-placeable; no hole nesting is permitted.

## Explicitly deferred — DXF operation fidelity

The following are not Phase 4 optimizer acceptance criteria in ADR-010; they remain a blocking export-fidelity workstream for the later DXF export gate and must be completed before mixed-operation DXF export is advertised:

- Explicit user-controlled Cut / Engrave / Score / Ignore mapping; never infer operations from layer names.
- Preservation and ownership of open engraving/score paths.
- Transforming operation paths with their owning part.
- Mixed-operation DXF export and re-import verification for layers, colors, open/closed state, and provenance.

The current UI's all-closed-contours-are-cut confirmation remains a documented limitation until that workstream is completed. Do not remove the safety confirmation without replacing it with explicit mapping and validation.

## Phase 4 acceptance

- [x] Deterministic bounded optimizer implemented.
- [x] Independent geometry validation retained for every candidate.
- [x] Adversarial quality regression added and executed.
- [x] Strict RPC/UI controls and cancellation/progress wired.
- [x] Full CI passed on the implementation head.
- [x] No merge to `main` or `integration` without explicit user approval.
