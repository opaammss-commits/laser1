# Nesting V4 — Engine and Live Decision Preview

## Status
Active QA branch: `qa/nesting-v4-live-optimization`
Baseline: Nesting V3 Phase 9.
V4 is a QA candidate, not yet a release. SmartCAD parity has not been established.

## Implemented in the current candidate
- Deterministic multi-start optimization with a balanced five-order default and an optional nine-order high-effort mode, under an aggregate candidate-evaluation budget.
- Candidate generation from actual contour-vertex and vertex-to-edge/edge-to-vertex contact anchors, with a prioritized V3 axis-aligned edge-anchor baseline.
- Deterministic sampling and a hard cap of 4,096 generated contour anchors per candidate search.
- Every candidate continues to pass the independent polygon collision and sheet-boundary validator.
- The solid outer contour remains the collision obstacle; internal voids are never available nesting space.
- Genuine immutable placement snapshots are streamed after real accepted placements, throttled to protect IPC and rendering.
- Live metrics include strategy, global snapshot sequence, placed/total parts, current-strategy candidate evaluations, sheet count, material area, and per-sheet utilization/waste.
- The operator can accept only a fully placed visible snapshot. The UI sends that exact snapshot sequence; the engine retains a bounded snapshot history, stops cooperatively, freezes that exact geometry, revalidates it, and returns it as the authoritative result.
- DXF export consumes the accepted result directly; it does not rerun the layout.
- Cancellation remains available while the engine is running.

## Geometry and data invariants
- Never place a part inside another part's hole or internal void.
- Never modify source DXF files.
- Preserve source layer and operation mapping.
- Preserve open engraving and score paths.
- Do not mark a result complete when any part is unplaced or any final geometry diagnostic exists.
- Keep candidate generation bounded for dense flattened curves and reject oversized preview payloads.

## Current search strategy and limitations
V4 currently uses bounded contour-contact candidate generation and five deterministic input-order heuristics by default (up to nine in high-effort mode). It is a stronger search than V3's edge-only candidate generator, but it is not a full No-Fit Polygon implementation and is not a proof of global optimality. The candidate generator and multi-start search must be benchmarked on identical inputs before claiming a quality improvement. No SmartCAD parity or superiority claim is allowed without a direct controlled comparison.

## Benchmark plan
`engine/benchmarks/benchmark_nesting_v4.py` compares:
- V3 baseline: original edge-anchor candidate generation with five strategies.
- V4 candidate: contour-vertex candidate generation with nine strategies.
- Identical fixed irregular, concave, thin, and mixed-size fixture parts, sheet size, spacing, rotation step, and aggregate candidate-evaluation budget.
- Elapsed time, candidate evaluations, sheet count, placed/unplaced parts, diagnostics, material utilization, and waste.
Linux and Windows benchmark reports are uploaded as workflow artifacts.

## Acceptance and export rules
- A snapshot is eligible for approval only when every imported part is placed.
- The approval request includes the exact sequence currently displayed in the UI.
- The engine must not substitute a newer hidden snapshot for the sequence the operator selected.
- If the selected snapshot has expired from the bounded history, reject the approval and ask for the newest visible snapshot; never silently accept a different one.
- Revalidate the frozen geometry before finalizing and exporting.
- If revalidation fails, do not export.

## Required release gates
- Python engine and RPC tests pass.
- TypeScript lint/build pass.
- Rust compile and sidecar integration pass.
- Windows WebView2 E2E proves live preview and exact snapshot approval.
- No-hole-nesting regression tests pass.
- Linux and Windows V3/V4 benchmark artifacts are available and reviewed.
- Windows offline NSIS installer build, embedded WebView2 verification, SHA-256 capture, clean-runner installation, and startup smoke test pass.
- Keep the PR draft and do not merge without explicit user approval.
