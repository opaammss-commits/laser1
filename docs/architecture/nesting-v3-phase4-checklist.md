# LaserCalc V3 Nesting — Phase 4 Optimization

- Status: In progress — optimizer and CI acceptance gates verified; mixed-operation fidelity remains blocking
- Base: `qa/nesting-v3-phase-3-export-integration`
- Work branch: `qa/nesting-v3-phase-4-optimization`
- Scope: improve layout quality while preserving deterministic, bounded, independently validated geometry placement.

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
10. [x] Run full Linux, Windows, WebView2, sidecar packaging, and dependency audit CI on head `89490697b7b76b0a32987a19542240038773afcf`; all four CI jobs passed in run `52986438636`.
11. [ ] Complete remaining import/export fidelity remediation: explicit operation mapping for open paths. [x] Add opt-in nested INSERT BYBLOCK/BYLAYER effective-color resolution to the Nesting import traversal.
12. [ ] Add round-trip DXF tests for mixed cut/engrave/score entities and effective color/layer verification. [x] Add a regression fixture for nested INSERT BYBLOCK inheritance from the top-level INSERT.

## Current optimizer behavior

- At most five deterministic ordering strategies are compared.
- Each strategy calls the existing LaserCalc placement core; it does not use an external nesting engine.
- Each candidate still passes the existing independent geometric validator.
- The default aggregate budget is 2,000,000 candidate evaluations, with a hard cap of 20,000,000.
- This is a bounded heuristic search, not a mathematical guarantee of global optimality.
- Internal voids remain non-placeable; no hole nesting is permitted.

## Remaining Phase 3 fidelity limitations to close

### Operation mapping
- Replace the all-closed-contours-are-cut confirmation with an explicit operator-controlled mapping of source layers/entities to `cut`, `engrave`, and `score`.
- Closed and open geometry must be retained in a typed operation model.
- Only cut geometry participates in part grouping and nesting; engraving/score paths travel with their owning source part and are transformed/exported with it.
- Unmapped or ambiguous geometry must block export with actionable diagnostics, never be guessed from layer names.
- Export must preserve open/closed state, entity geometry, operation mapping, source layer, and provenance.

### Color inheritance
- Resolve DXF entity color semantics for explicit ACI, explicit true color, BYLAYER, and BYBLOCK during Nesting import (implemented; automated regression added).
- For nested INSERT chains, apply the effective parent INSERT color/layer inheritance in the correct order.
- Preserve both source color declarations and resolved effective colors in provenance.
- Re-import verification must compare the effective visual color and layer/operation assignment, not only vertex coordinates.

## Acceptance gates

- The optimizer must be deterministic and obey its aggregate budget.
- It must never place a part inside another part's void.
- On a fixed benchmark corpus, it must improve at least one quality metric over source-order greedy without worsening the primary objective, or explain why the source-order result is already optimal within the tested candidate set.
- Mixed-operation DXF import/export must round-trip without losing open paths, layer mapping, color semantics, or source provenance.
- Full Windows WebView2 E2E and all existing CI jobs must pass (verified on the current head; re-run after any subsequent code change).
