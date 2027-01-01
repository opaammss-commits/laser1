# LaserCalc V5 — Development and Release Qualification Checklist

Repository: `opaammss-commits/laser1`

## Branch safety and continuation point

- [x] Verified repository default branch is `main`; current main head observed during audit: `0cb774bd5e7d561a0aeb98cfeab175d48430de04`.
- [x] Verified V4 baseline: `6d07c95cdb66aff6e3e0354b54e163f692d5ca9f`.
- [x] Verified original V5 branch: `v5/major-nesting-overhaul` at `8e71e4808a573c98d1099f154a806c814706f660`.
- [x] Verified QA branch had advanced to `b6544b3d2f6c1aa3e4017e05a285db18e3114482`, 34 commits beyond the V5 branch merge base.
- [x] Created isolated continuation branch `v5/continuation-stage1-7` from the verified QA head.
- [x] No changes to `main`, V4, or either source branch; no merge performed.
- [ ] Keep all development on `v5/continuation-stage1-7` unless a documented reason requires another isolated branch.

## Stage 1 — Repository audit and technical baseline

- [x] Audited current remote refs, commit history, branch divergence, relevant repository tree, existing tests, workflows, and recent Actions runs.
- [x] Rechecked QA after it advanced five commits beyond the original continuation point; selectively carried forward its acceptance-idempotency fix, E2E suite closure/selector fix, RPC regression test, and removal of temporary UI debug traces without merging branches.
- [x] Confirmed the root architectural weakness: greedy per-order placement creates sheets sequentially; placements are not globally reconsidered inside an individual greedy run.
- [x] Confirmed the current V5 engine includes deterministic ordering strategies, a conservative area lower bound, bounded candidate budgets, sparse-sheet-first global repacking, cancellation checks, and immutable source provenance.
- [x] Confirmed collision validation treats every part's outer contour as solid; internal voids remain forbidden placement space.
- [x] Confirmed the V5 branch contains geometry, placement, RPC, DXF import/export, UI preview, and regression coverage.
- [ ] Locate and identify the exact user DXF that produced the reported 15-sheet V4 result. No DXF file is tracked in the audited repository tree, and the available Library DXF candidates cannot yet be confirmed as that exact file.
- [ ] Run the exact original file through V4 and V5 with identical settings.

**Stage 1 status: audit substantially complete; real-world baseline blocked on exact source DXF identification.**

## Stage 2 — Major nesting engine optimization

- [x] Retained existing multi-start ordering and sparse-sheet-first whole-layout repack.
- [x] Preserved conservative area lower-bound calculation as a bound, not a placement promise.
- [x] Corrected premature early termination: reaching the area sheet lower bound no longer prevents later bounded strategies from improving the arrangement.
- [x] Global repack now remains eligible after the area lower bound is reached.
- [x] Replaced the ineffective fixed-sheet waste tie-breaker with a deterministic bounding-envelope fragmentation proxy. For fixed sheet dimensions, total material utilization is determined by sheet count and cannot distinguish layouts with the same sheet count.
- [x] Kept feasibility and sheet count ahead of compactness in the lexicographic objective.
- [x] Added regression tests proving that (a) a more compact layout wins when sheet count is equal and (b) global repack still runs after the area lower bound is reached.
- [x] Kept independent geometric validation, spacing, margins, rotation constraints, source identity, and hole-nesting prohibition intact.
- [ ] Benchmark runtime and quality on the exact 15-sheet production DXF.
- [ ] Evaluate whether further local-search or contact-point techniques improve real-file results enough to justify their cost.

**Stage 2 status: implementation and deterministic regression evidence present; production acceptance remains open.**

## Stage 3 — Advanced geometry and multi-objective optimization

- [x] Geometry-aware deterministic sort strategies remain available.
- [x] Multi-objective ranking now compares feasibility, sheet count, bounding-envelope fragmentation, vertical compactness, and candidate evaluations in that order.
- [x] Concave and mixed-aspect geometry regression remains in the suite.
- [x] Internal holes are not available as nesting regions; a dedicated regression verifies this at optimizer level.
- [ ] Benchmark alternative NFP/Minkowski/contact-point or local-search techniques before adopting them. They are not claimed as implemented.
- [ ] Add production-scale geometry benchmarks and compare alternatives using the original DXF.
- [ ] Do not claim a global optimum.

**Stage 3 status: core geometry safeguards and compactness objective are implemented; advanced algorithm evaluation and real-file qualification remain open.**

## Stage 4 — Live UI, RPC integration, and scroll stability

- [x] Existing Python RPC exposes nesting run, acceptance, cancellation, and live progress/snapshot flow.
- [x] Existing UI keeps the latest complete live snapshot available for approval and preserves the approved snapshot for final validation.
- [x] Existing tests cover snapshot acceptance, stale event handling, cancellation, and export-disabled workflow.
- [x] UI polling serializes event requests and ignores stale job snapshots.
- [x] Added and passed a WebView2 test that scrolls during repeated live snapshot updates; the measured document scroll delta was 0 px.
- [ ] Verify the actual root cause of the reported scroll jump in WebView2; do not mark fixed based only on component inspection.

**Stage 4 status: RPC and approval flow implemented; WebView2 scroll-stability and cancellation E2E checks passed.**

## Stage 5 — DXF import, classification, and export

- [x] Existing DXF tests cover closed contours, open paths, operation mapping, source provenance, and mixed open/closed export/re-import.
- [x] Exporter validates output by reopening DXF and checking units, entity count, geometry, layer/color, and open/closed state.
- [x] Export uses the frozen accepted layout; it does not invoke the optimizer again.
- [ ] Verify mixed and difficult production DXFs from CorelDRAW.
- [ ] Verify output behavior in RDWorks V8 on a real machine.
- [ ] Review whether safe partial import can preserve unrelated valid parts while reporting unsupported entities without silently dropping geometry.

**Stage 5 status: substantial automated coverage exists; production application compatibility and partial-import policy remain open.**

## Stage 6 — Performance, stability, and architecture

- [x] Existing Tauri + Rust + Python sidecar architecture retained.
- [x] Nesting candidate work remains in the Python engine, outside the React UI thread.
- [x] Candidate budget and cooperative cancellation remain bounded.
- [x] Identical-input determinism is covered by regression tests.
- [ ] Measure memory and responsiveness on high-vertex and high-part-count real files.
- [x] Confirmed cancellation and recovery through the Windows WebView2 E2E workflow.
- [ ] Establish production performance thresholds using representative workshop files.

**Stage 6 status: architecture and deterministic budget controls present; production-scale performance qualification remains open.**

## Stage 7 — Comprehensive QA and release qualification

- [x] Dedicated V5 nesting regression workflow passed on commit `9c0e63da4e9d95468b769f37c38e89bc1af924cd`: 75 tests passed.
- [x] The same run's deterministic 12-part benchmark passed with zero unplaced parts and zero layout diagnostics.
- [x] 12-part benchmark: V4-compatible baseline = 4 sheets, 66.375% utilization, 0.210 s; V5 = 3 sheets, 88.5% utilization, 0.905 s. V5 placed all 12 parts; bounding-envelope waste decreased from 210 to 138 mm². This is a synthetic fixture only, not evidence that the 15-sheet real-world failure is fixed.
- [x] Traced the TypeScript syntax failure to a missing closing brace for the WebDriver E2E `describe` suite; carried forward the verified QA fix and added an explicit `node --check` guard. The full TypeScript project scan remains enabled.
- [x] Full CI run `53187012404` passed on commit `eaf2aca8d80b82ce62bf4df3691c30910d7ffa23`.
- [x] Full Python suite: 183 tests passed; TypeScript, Node E2E syntax, and Vite production build passed.
- [x] Rust core, SQLite repository, refund ledger, Rust-to-Python sidecar integration, and dependency vulnerability audit passed.
- [x] Windows WebView2 E2E: 6/6 spec files passed; nesting workflow 4/4 tests passed, including scroll stability and cancellation.
- [x] Dedicated V5 nesting workflow: 75 tests passed; 12-part synthetic benchmark improved from 4 sheets to 3 with zero unplaced parts and zero validation diagnostics.
- [ ] Build and verify Windows x64 NSIS installer from the current continuation branch with offline WebView2 packaging.
- [ ] Verify installer integrity and SHA-256 for the current continuation build.
- [ ] Run clean Windows VM installation without network access if infrastructure supports it.
- [ ] Execute the exact 15-sheet production DXF acceptance benchmark.

**Stage 7 status: full CI and WebView2 E2E passed; current-branch installer qualification and the original production DXF benchmark remain open.**

## Stage 8 — User installation and acceptance

- [ ] **LOCKED — do not start without explicit user approval.**
- [ ] Deliver installer and guide installation only after Stage 7 qualification.
- [ ] Verify real DXF workflow and export on the user's computer.
- [ ] Record user acceptance or remaining defects.

## Current verified continuation state

- Branch: `v5/continuation-stage1-7`
- CI-qualified source commit: `eaf2aca8d80b82ce62bf4df3691c30910d7ffa23`
- Base: QA head `b6544b3d2f6c1aa3e4017e05a285db18e3114482`
- V5 nesting workflow: passed, 75 tests; full Python/Frontend/Rust/Security/WebView2 CI passed on `eaf2aca`.
- Installer build from the continuation branch: pending.
- Main/V4/source branches: unchanged.
- Stage 8: locked.
