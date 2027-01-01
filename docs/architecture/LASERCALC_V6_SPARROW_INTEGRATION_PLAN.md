# LaserCalc V6 — Sparrow Integration and Release Qualification

Status: **Integrated candidate under qualification. Do not treat as production-approved until the release gates below pass.**

## 1. Scope and invariants

V6 introduces the pinned Sparrow 0.3.0 Rust optimizer into the existing LaserCalc desktop workflow while preserving the current UI, DXF import/export, operation mapping, source provenance, progress snapshots, cancellation, and operator acceptance behavior.

Non-negotiable geometry invariants:

- Fixed material-sheet mode remains supported.
- Automatic material-sheet sizing is bounded by separately configured machine-bed dimensions.
- Edge margins and part-to-part spacing are enforced.
- Parts are packed as solid outer contours. Internal voids are never available for hole nesting.
- Engraving/score operation paths and source provenance survive every transform.
- Every accepted Sparrow candidate is independently revalidated by LaserCalc before preview/export.
- The V5 regression suite remains a required baseline.

## 2. Pinned upstream components

- Sparrow: JeroenGar/sparrow, tag v0.3.0, MIT.
- jagua-rs: 1.0.0, MPL-2.0.
- Sparrow 0.3.0 requires Rust 1.90 and uses jagua-rs 1.0.0.
- Sparrow is an irregular strip-packing optimizer, not a ready-made fixed-bin/multi-sheet optimizer.

The Windows packaging workflow builds the pinned Sparrow executable, smoke-tests it with a real polygon, and packages its license materials. It also generates a resolved Rust dependency inventory and bundles vendored dependency source, plus the jagua-rs MPL source archive.

## 3. Integration boundary

The existing Python sidecar remains authoritative for DXF import, contour validation, grouping, operation paths, provenance, final geometry validation, export, UI-facing events, cancellation, and acceptance.

The sidecar launches the separately compiled Sparrow executable from the same offline bundle. It writes the Sparrow 1.0-compatible JSON instance into a private temporary directory, invokes the executable, and reads its final JSON solution. It does not open a network listener or pass UI-provided filesystem paths to Sparrow.

The bridge:
1. Sends stable per-part IDs, outer contours only, explicit rotation policy, and minimum spacing.
2. Rejects missing/duplicate IDs, reflections, non-finite transforms, and incomplete solutions.
3. Preserves original LaserCalc geometry and applies Sparrow transforms back to outer contours, void metadata, and operation paths.
4. Terminates the native process on cancellation or operator acceptance.
5. Never treats Sparrow output as trusted until LaserCalc's validator accepts it.

Sparrow's CLI does not currently provide LaserCalc's live progress protocol. Progress snapshots remain owned by the Python sidecar; the final Sparrow layout is published only after independent validation.

## 4. Current multi-sheet and sheet-sizing implementation

Sparrow solves strip-packing subproblems; LaserCalc owns rectangular sheet allocation.

The current V6 candidate uses a bounded hybrid coordinator during qualification:
- The existing deterministic V5 multi-sheet allocator provides a safe initial sheet assignment and fallback.
- A one-sheet job is optimized directly by Sparrow.
- For multi-sheet jobs, Sparrow is invoked only for area-feasible sheet consolidation candidates. A combined pair is skipped without launching the optimizer when the sum of solid outer-contour areas already exceeds usable sheet area.
- Up to six consolidation attempts are allowed, each with a one-second Sparrow budget.
- Up to eight largest baseline-unplaced parts receive a bounded Sparrow recovery attempt.
- If a candidate is too wide or fails independent validation, the existing validated baseline layout is retained. Missing or failed Sparrow executable is an error, not a silent V5 fallback.

This is intentionally conservative. It is **not yet a complete replacement of the V5 multi-sheet bin allocator**. The hybrid is retained until the exact original 15-sheet DXF can be tested and a Sparrow-first allocation strategy demonstrates equal or better sheet count, utilization, and runtime.

Automatic sheet sizing is implemented as a LaserCalc-owned post-solve step. It crops each sheet to the minimum axis-aligned envelope of the transformed outer contours and operation paths, adds the configured edge margin, revalidates the cropped layout, and rejects any result exceeding machine-bed dimensions. Fixed sheet mode is unchanged.

## 5. Benchmark evidence and limits

The deterministic 12-part scattered-rectangle fixture has been run with identical input and settings:

- V5: 12/12 placed, 0 unplaced, 3 sheets, 88.5% material utilization, approximately 0.806 seconds.
- Initial sequential Sparrow experiment was much slower and was rejected.
- The optimized hybrid measured approximately 0.818 seconds on the same fixture, with the same 3 sheets, 12/12 placed, 88.5% utilization, and zero validation diagnostics (runtime ratio approximately 1.015).

This demonstrates no material regression on that synthetic fixture, not a quality or speed improvement. It is not a SmartCAD comparison and is not a substitute for the user's original real-world DXF.

The original DXF that previously produced 15 sheets has not been found in the repository, current Project files, or Library search. Real-world acceptance testing and any SmartCAD parity claim remain blocked until that exact file is supplied.

## 6. Automated qualification

The V6 regression workflow:
- Builds the pinned Sparrow 0.3.0 binary on Linux.
- Runs Python geometry/nesting regressions.
- Runs direct Sparrow bridge and full-engine smoke tests.
- Runs fixed-sheet and automatic-size validation tests.
- Runs the V5 baseline and V6 comparison benchmarks.
- Uploads the JSON benchmark report as an artifact.

The Windows installer workflow:
- Builds Sparrow x64 and runs a Windows-native polygon smoke test.
- Downloads the pinned jagua-rs MPL source.
- Generates a Rust dependency license inventory and vendored source archive.
- Bundles Sparrow, Python sidecar, licenses, and source materials into the Tauri resource directory.
- Builds the offline WebView2 NSIS installer.
- Verifies installer size/SHA-256, embedded WebView2 payload, and clean-runner silent install/startup.

## 7. Release gates

V6 is not complete until all of the following are true:

- Current V6 Python tests, native Sparrow integration tests, and V5 regressions pass.
- The real multi-sheet consolidation test passes with independent geometry validation.
- The benchmark report is uploaded and reviewed.
- Windows x64 Sparrow smoke test passes.
- Offline NSIS installer builds, embeds Sparrow and all required notices/source materials, and passes clean-runner silent install/startup.
- Installer SHA-256 and artifact link are recorded.
- The exact original 15-sheet DXF is tested before claiming the original failure is resolved.
- No installation on the user's computer and no merge to main without explicit approval.

## 8. Implementation checklist

- [x] Isolated V6 branch created from the verified V5 baseline.
- [x] Sparrow 0.3.0 and jagua-rs 1.0.0 compatibility reviewed and pinned.
- [x] Python-to-Sparrow adapter and output validation implemented.
- [x] Sparrow-backed single-sheet optimization and bounded multi-sheet consolidation implemented.
- [x] Fixed and automatic sheet sizing implemented with separate machine-bed limits.
- [x] Operation-path bounds and no-hole invariants included in validation.
- [x] Linux native Sparrow binary smoke test passed.
- [x] Windows native Sparrow polygon smoke test passed.
- [x] Synthetic V5/V6 benchmark and JSON artifact workflow added.
- [ ] Area-feasible multi-sheet Sparrow consolidation integration test passes.
- [ ] Full current regression suite passes after the latest consolidation changes.
- [ ] Windows dependency license/source packaging passes.
- [ ] Final Windows x64 offline NSIS installer and SHA-256 verified.
- [ ] Exact original 15-sheet DXF acceptance test completed.
