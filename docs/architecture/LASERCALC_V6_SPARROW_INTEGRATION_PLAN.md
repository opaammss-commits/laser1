# LaserCalc V6 — Sparrow Integration Architecture & Gate Review

Status: **Architecture review in progress. No Sparrow runtime integration is claimed yet.**

## 1. Scope and invariants

V6 replaces the V5 nesting search engine while preserving the current LaserCalc UI, DXF import/export workflow, operation paths, file provenance, sheet settings, rotation settings, cancellation/progress events, and operator acceptance flow.

Non-negotiable geometry invariants:

- Multi-sheet placement remains supported.
- Fixed rectangular sheet mode remains supported.
- Automatic sheet sizing must stay within the configured machine bed and respect edge margins and part spacing.
- Parts must never be placed inside another part's internal void (no-hole nesting).
- Every result must be independently revalidated before it is shown as accepted or exported.
- Existing V5 tests and benchmark fixtures remain regression gates.

## 2. Repository facts verified

- The current desktop app is Tauri/Rust and declares Rust 1.89 in `apps/desktop/src-tauri/Cargo.toml`.
- Nesting currently runs in the Python sidecar under `engine/lasercalc_engine/nesting/`.
- The existing placement engine is deterministic, bounded, multi-sheet, and validates placements independently.
- Geometry validation deliberately treats each part's outer contour as a solid obstacle; internal voids are metadata only. This is the current no-hole guarantee.
- The desktop command layer already exposes file selection, layer inspection, job start/cancel, event polling, and operator acceptance commands. These contracts must not be broken.
- The existing V5 nesting regression workflow only auto-runs for `v5/**`; it has been extended to run on `v6/**` as well.

## 3. Sparrow compatibility findings

The official Sparrow `v0.3.0` release is a Rust 2024 crate requiring Rust **1.90** and pins `jagua-rs = 1.0.0`. Its public optimizer accepts `SPInstance` and returns `SPSolution`.

Sparrow is an irregular **strip-packing** optimizer, not a ready-made fixed-bin / multi-sheet optimizer. Therefore, adding Sparrow as a dependency does not by itself satisfy LaserCalc's multi-sheet requirements.

The release's input contract requires an explicit per-item rotation policy and a minimum item separation. It rejects legacy orientation fields and item holes. LaserCalc must convert its validated outer contours to solid items and preserve its own source geometry/provenance outside the optimizer.

The jagua-rs 1.0.0 dependency is MPL-2.0. Redistribution and source-notice obligations must be reviewed and satisfied before shipping the Windows installer.

## 4. Proposed integration boundary

Keep LaserCalc's current DXF import, contour grouping, provenance, operation paths, UI event protocol, and final validation authoritative.

Keep the Python sidecar authoritative for DXF import, contour validation, provenance, operation paths, export, cancellation, progress, and acceptance. The current Tauri bundle already packages the complete Python sidecar directory as a resource. The least disruptive native integration is therefore a separately compiled Rust optimizer executable bundled beside the Python sidecar and invoked by the existing Python nesting orchestrator through a versioned, length-limited JSON stdin/stdout contract. This avoids porting the DXF pipeline or changing the frontend/Tauri command contract. Do not add network listeners or pass raw filesystem paths from the UI into the optimizer.

Introduce this Rust-native optimizer adapter behind the existing Python nesting-job boundary:

1. Convert each validated LaserCalc part to a Sparrow/jagua item using only its outer cut contour.
2. Preserve a stable LaserCalc part ID for every optimizer item; never rely on positional IDs.
3. Pass the configured rotation policy and minimum spacing explicitly.
4. Use a bounded multi-sheet coordinator around Sparrow. Each sheet result is only a candidate until it passes LaserCalc's independent polygon, margin, spacing, and no-hole validation.
5. Map optimizer transforms back to LaserCalc placements without losing source handles, operation paths, file names, or instance provenance.
6. Keep cancellation, progress, preview snapshots, acceptance, and DXF export behavior compatible with the existing UI contract. The Rust process must support cooperative cancellation and structured progress messages over its stdio protocol; Python remains the owner of UI-facing event snapshots.
7. If Sparrow cannot find a valid candidate within the configured budget, return a precise unplaced reason; never silently relax geometry constraints.

## 5. Multi-sheet and automatic sheet-size strategy — unresolved gate

Sparrow's SPP optimizer minimizes strip width for a fixed strip height. It does not expose a native fixed-rectangle multi-bin solution. The coordinator must therefore be benchmarked before choosing one of these approaches:

- Sequential bounded SPP: fill one fixed-size sheet, validate that the resulting strip fits the sheet width, remove placed items, then continue with remaining items.
- Multi-start / partitioned SPP: use deterministic seeds and alternative item subsets to reduce failures caused by a single strip solution.
- Jagua-based fixed-bin search: only if sequential SPP proves too weak for fixed-bin feasibility or sheet utilization.

Automatic sheet sizing must be a LaserCalc-owned post-solve/container policy and must never exceed machine-bed dimensions. It must not be confused with Sparrow's strip width minimization.

No approach is approved for production until it passes the same real DXF corpus and reports sheet count, unplaced parts, utilization, runtime, and independent geometry diagnostics.

## 6. Compatibility and build gates

Before dependency integration:

- Raise the desktop Rust toolchain minimum to at least 1.90, or prove a compatible pinned Sparrow release that supports the current toolchain.
- Pin Sparrow to an exact release/commit and verify the resolved jagua-rs version from Cargo.lock.
- Review the full transitive license set and include required MPL-2.0 notices/source availability in the distribution.
- Confirm the existing Tauri command and sidecar RPC contracts remain backward compatible.
- Extend the sidecar build script and Windows PE import validation to bundle and verify the Rust optimizer executable; verify the final Tauri resource layout includes it.
- Add deterministic fixtures for fixed sheets, multi-sheet continuation, rotation, tight spacing, impossible parts, automatic sizing, and no-hole nesting.
- Compare V5 and V6 on identical DXF inputs; do not report SmartCAD parity without running the same files and recording measured results.

## 7. Release gates

V6 is not complete until all of the following are true:

- Rust/Python/frontend regression suites pass.
- New Sparrow adapter and multi-sheet tests pass.
- Independent final geometry validation reports zero overlaps, zero margin violations, and zero hole nesting.
- Real DXF benchmark report includes reproducible settings and measured results.
- Windows x64 installer builds successfully in GitHub Actions and includes required license notices.
- Installer SHA-256 is recorded.
- No installation on the user's computer and no merge to `main` without explicit approval.

## 8. Current implementation status

- [x] Isolated V6 branch created from the verified V5 baseline.
- [x] Existing nesting regression workflow enabled for `v6/**`.
- [x] Repository integration boundary and Sparrow compatibility reviewed.
- [ ] Sparrow adapter implementation.
- [ ] Multi-sheet coordinator implementation and benchmark qualification.
- [ ] Automatic sheet sizing integration.
- [ ] Full V6 regression and SmartCAD comparison.
- [ ] Windows x64 installer and SHA-256 release evidence.

