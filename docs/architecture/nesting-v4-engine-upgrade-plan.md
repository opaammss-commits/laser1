# Nesting V4 — Engine Upgrade and Live Decision Preview

## Status
Work branch: `feature/nesting-v4-live-optimization`
Baseline: Nesting V3 phase 9.
This document is the acceptance contract for V4. It does not claim that the engine has already met these targets.

## Product requirement
The operator must see genuine placement updates while the solver is running and must be able to accept the currently displayed valid layout. The accepted layout must be the exact layout shown at the moment of acceptance; the application must not silently run a different final layout afterward.

## Non-negotiable geometry and data rules
- Never place one part inside another part's hole or internal void.
- Never modify source DXF files.
- Preserve source layer and operation mapping.
- Every proposed placement must pass the same geometry validator used by final validation.
- Keep open engraving and score paths intact.
- Never label a layout as accepted/complete if any placement or final validation diagnostic fails.
- Cancellation and acceptance must be cooperative and must not leave a background worker running.

## V4 engine work
1. Replace the V3-only greedy edge-anchor search with a stronger irregular-polygon placement strategy. Evaluate a robust no-fit-polygon / configuration-space approach where supported by the existing geometry model; retain an independently validated fallback.
2. Improve candidate generation beyond only sheet edges and the axis-aligned bounds of already placed parts. Candidate generation must use actual polygon geometry and preserve the no-hole-nesting rule.
3. Expand optimization beyond five fixed input sort orders. Use bounded deterministic multi-start search and controlled perturbation/restart, with an explicit time/evaluation budget and reproducible seed.
4. Rank solutions lexicographically: zero unplaced parts, fewer sheets, then lower material waste / better compactness. Do not trade a missing part for a superficially lower waste score.
5. Expose honest metrics: candidate evaluations, elapsed time, strategy/restart, placed count, sheet count, material utilization, and waste.
6. Add benchmark fixtures spanning convex, concave, highly irregular, thin, mixed-size, and multi-sheet DXFs. Compare V3 baseline and V4 on identical inputs.

## Live preview and operator acceptance
1. The placement engine emits immutable placement snapshots after actual accepted placements, throttled/batched to avoid excessive IPC payloads.
2. Each snapshot identifies its strategy/restart, sequence, placed count, sheet layouts, and metrics. It contains real transformed geometry, not UI-generated animation.
3. The UI renders the latest snapshot while the solver continues.
4. Provide explicit actions: **Accept this layout**, **Continue optimizing**, and **Cancel**.
5. Accepting must atomically freeze the exact latest snapshot. The engine must stop cooperatively and return that snapshot as the authoritative result; no later strategy may overwrite it.
6. The UI must show a clear accepted state and only then allow export. Export must use the accepted snapshot and re-run independent geometry validation before writing DXFs.
7. If the snapshot is incomplete or fails validation, acceptance is disabled and the reason is shown.

## Performance and reliability
- Use bounded event frequency and payload size; avoid sending full geometry on every candidate evaluation.
- Keep the UI responsive during long searches.
- Preserve cancellation behavior and clean job-registry lifecycle.
- Do not let a stale event from an earlier strategy/job replace a newer snapshot.
- Include protocol schema and contract tests for snapshot, accept, continue, cancel, and result events.

## Required verification before calling V4 ready
- Unit tests for geometry, no-hole-nesting, snapshot consistency, optimizer ordering, and deterministic budgets.
- RPC tests proving accepted snapshot identity equals the returned/exported layout.
- Frontend tests proving live updates render and acceptance freezes the exact visible snapshot.
- E2E test covering start → observe live placements → accept → verify output.
- Benchmark report comparing V3 and V4 on the same fixture set, including time, sheets, utilization, and unplaced parts.
- Full CI and a new Windows installer built from the V4 branch.
- Do not merge the V4 branch or tell the user to install it until these checks pass and the user approves.

## Current known V3 limitation
The V3 placement engine is a bounded greedy edge-anchor search. Its optimizer compares up to five deterministic part orderings. It does not yet establish parity with SmartCAD, and the existing UI only receives progress notifications followed by the final result. V4 must address these gaps rather than presenting progress percentage as live nesting.
