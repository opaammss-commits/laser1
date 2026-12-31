# LaserCalc V3 Nesting — Phase 8 QA and Release Qualification

- Status: Phase 8 QA gates are implemented; final CI, installer re-qualification, and real workshop DXF acceptance remain pending.
- Work branch: `qa/nesting-v3-phase-8-qa-release-v2`, based on the current Phase 7 implementation head.
- Architecture source: ADR-010, Phase 8.
- Scope: adversarial geometry, regression corpus, repeatability, performance, real workshop DXFs, Windows sidecar, installer, and user acceptance.

## Product and safety invariants

- No part-in-hole nesting; internal voids are occupied/forbidden placement regions.
- No source DXF mutation and no output overwrite.
- No silent loss of entities or operation paths.
- Partial or invalid layouts are never exported as verified.
- Deterministic results for a fixed input/settings/engine version.
- Bounded search, bounded DXF intake, bounded preview payload, cooperative cancellation.
- Native opaque file/directory tokens remain the only UI filesystem capability.
- No financial calculations or SQLite ownership is moved into the Python geometry engine.

## QA matrix

1. [ ] DXF format/version and units: millimeters, inches, unitless override, unsupported units, corrupt/truncated files.
2. [ ] Geometry: convex, concave, narrow necks, tiny features, repeated vertices, duplicate contours, self-intersections, touching/crossing contours, nested voids, deep islands, non-planar entities.
3. [ ] Entity coverage: LINE, LWPOLYLINE, POLYLINE, ARC, CIRCLE, ELLIPSE, SPLINE, INSERT transforms, BYLAYER/BYBLOCK color inheritance, unsupported entities.
4. [ ] Operation fidelity: explicit Cut / Vector Engrave / Score / Ignore mapping; open paths; closed engraving paths; unmapped and stale layers.
5. [ ] Placement: sheet edges, spacing boundaries, rotations, locked orientation, oversized parts, quantities, multiple sheets, forbidden internal voids.
6. [ ] Failure behavior: cancellation at import/placement/export, invalid RPC, oversized inputs, preview point cap, output collision, disk/write failures.
7. [ ] Export: preserve-source and standardized layers, units, coordinates, colors, entity types, operation mapping, manifest provenance, re-import validation, source immutability.
8. [ ] Determinism: repeated same-job runs, stable instance IDs, stable manifest ordering, no output name collisions.
9. [ ] Performance: increasing entity counts, high-vertex contours, many parts, many sheets, candidate-budget exhaustion, memory ceiling.
10. [ ] Desktop: Windows sidecar build, Tauri token boundary, WebView2 workflow, offline startup, runtime memory capture, installer launch/uninstall.
11. [ ] Build the offline Windows sidecar/installer from this QA branch and verify artifact contents, PE imports, hashes, and installer launch on a clean Windows account.
12. [ ] Real-world qualification: CorelDRAW/RDWorks-produced workshop DXFs supplied by the product owner and checked against expected machine-side behavior.
13. [ ] Release: clean CI matrix, dependency audit, installer hash/size, installation on a clean Windows account, smoke test and rollback notes.

## Execution evidence

- [x] Added a deterministic bounded-load regression using 24 generated parts; every requested part must be either placed or explicitly reported as unplaced.
- [x] Added an engine-level regression proving a part cannot use another part's internal void as sheet capacity.
- [x] Added an end-to-end import → nest → export regression that compares the source DXF SHA-256 before and after.
- [x] Added the deterministic 24-part stress test to the CI Python test matrix.
- [x] Added mixed-operation source-byte immutability and ignored-entity provenance regression coverage.
- [ ] Final full CI matrix for the rebased Phase 8 head must pass; do not treat earlier/cancelled runs as final evidence.
- [x] First offline installer run built the Python sidecar and identified a PE-audit false negative for Shapely's package-registered `Shapely.libs` DLL directory; the audit now models that documented runtime search directory explicitly.
- [ ] Re-run offline installer qualification on this Phase 8 branch after the PE-audit correction and complete artifact/hash/clean-runner checks.

- Generated deterministic fixtures and automated adversarial tests can be qualified in CI.
- Real CorelDRAW workshop files and machine-side interpretation require actual representative files and operator acceptance; generated fixtures cannot substitute for those checks.
- Phase 8 cannot be marked complete while required real-world files, Windows release qualification, or any blocking regression remains unresolved.

## Review boundary

Keep the Phase 8 branch and PR separate from Phase 7. Phase 8 PR targets the Phase 7 QA branch, not `main` or `integration`. No merge to `main` or `integration` without explicit user approval.
