# ADR-010: LaserCalc V3 Multi-Sheet Nesting Architecture

- Status: Accepted for Phase 0 architecture baseline
- Date: 2026-12-31
- Scope: Independent DXF nesting engine and its desktop integration
- Decision owners: Product owner (user) and implementation workstream

## Context

LaserCalc already has a Tauri desktop shell, a React/TypeScript UI, a Python compute sidecar, framed JSON-RPC over stdio, DXF inspection/measurement code, Windows sidecar packaging, and an existing Nesting workspace that is intentionally disconnected from any engine.

V3 adds a LaserCalc-owned, multi-sheet nesting capability. It must not wrap or launch another nesting application. The existing V2 interface remains the visual foundation. The nesting implementation must be isolated from financial calculations, SQLite business persistence, and unrelated screens.

The current DXF measurement pipeline is not a nesting geometry engine. Entity extraction and path-length measurement do not by themselves provide validated closed contours, polygon topology, collision-safe placement, clearance offsets, or reliable export.

## Product decisions (authoritative)

1. Accept multiple DXF files in one nesting job.
2. Let the user set a quantity for each imported DXF. Expand quantities in the in-memory job model; never rewrite source files to duplicate parts.
3. Support configurable sheet width and height. Initial UI defaults remain 600 x 900 mm; the sheet size is not hard-coded.
4. Automatically allocate parts to additional sheets when required.
5. Expose configurable part-to-part spacing and sheet-edge margin. Existing UI defaults remain 0.1 mm spacing and 1 mm margin.
6. Support arbitrary-angle rotation using a configurable angular increment, plus rotation disabled, fixed orientation, and project-level/per-part rotation restrictions.
7. Provide grain/direction controls: unrestricted rotation, locked orientation, and user-selected allowed angle set per project or part.
8. Keep engraving/vector operation geometry associated with its part by default. Provide explicit user-selectable handling modes so engraving can travel with the part, be excluded from nesting while retained for output, or be handled as a separately managed operation group. Never silently discard engraving geometry.
9. Make clearance semantics explicit and selectable:
   - geometric-boundary clearance; or
   - laser toolpath-centerline clearance, which requires a known/configured kerf or offset model.
   The engine must not guess kerf. If required kerf data is missing, reject that mode with a clear actionable validation error.
10. Make curve-flattening/geometric approximation tolerance configurable. Report the selected tolerance and its unit in results.
11. Balance sheet count, material waste/utilization, and optimization runtime. The user can choose a balanced objective and runtime budget; no claim of mathematical global optimality.
12. Offer both DXF export modes:
   - preserve source layer names and colors where possible; and
   - standardized output layers, using an explicit editable layer mapping.
   The user selects the mode. Do not infer cut/engrave operation from layer names without an explicit mapping or user-confirmed rule.
13. Do not place any part inside another part's internal hole, cutout, or enclosed void. Such voids remain empty. This is an explicit product exclusion, not a future default or hidden optimization.
14. Export one DXF per produced sheet, with deterministic naming and a manifest linking each output to source file, source entity identity, quantity instance, and sheet index.
15. Preserve original DXF files unchanged. Never overwrite source files.

## Architecture decision

Keep the current desktop architecture:

- React/TypeScript: Nesting workspace, settings, job progress, sheet preview, statistics, warnings, and export controls.
- Tauri/Rust: file selection, app lifecycle, safe local file access, and sidecar process management. Rust remains the trust boundary for desktop capabilities.
- Python sidecar: DXF parsing adapter, geometry normalization, validation, placement, optimization, multi-sheet allocation, and DXF writing.
- Existing framed JSON-RPC 2.0 over stdio: add a versioned nesting contract with request validation, progress notifications, cancellation, and structured errors.
- Existing DXF analysis/time-estimation APIs remain separate. Nesting does not take ownership of finance math or SQLite domain rules.

Do not create a second application, separate service, web backend, or alternative sidecar protocol.

## Proposed internal modules

1. **DXF Intake** — bounded file reading, format/version checks, source identity, unit resolution, layer/color metadata, and warnings.
2. **Entity Expansion & Normalization** — resolve supported block references and transforms, normalize coordinates to millimeters only after units are resolved, and retain source provenance.
3. **Curve Approximation** — convert supported curves to deterministic line strings using the user-selected geometric tolerance; preserve exact primitives where safe for export.
4. **Part/Operation Grouping** — identify candidate closed part boundaries and associate engraving/marking paths according to explicit mapping and handling settings.
5. **Topology & Geometry Validation** — validate closure, planarity, self-intersection, degeneracy, duplicate contours, containment, and unsupported entities. Keep outer boundaries and internal voids distinct; voids are never placement regions.
6. **Clearance Model** — apply spacing and sheet margin under the selected geometric-boundary or toolpath-centerline semantics. Toolpath mode requires explicit kerf/offset inputs.
7. **Placement Candidate Generator** — generate valid translation/rotation candidates under project and per-part constraints.
8. **Collision & Boundary Validator** — enforce non-overlap, spacing, and sheet-edge constraints as hard constraints.
9. **Optimizer** — deterministic seedable heuristic search; evaluate sheet count, waste/utilization, and runtime as a multi-objective score.
10. **Multi-Sheet Allocator** — allocate unplaced parts to additional sheets and retain stable per-instance identities.
11. **DXF Exporter** — preserve-source or standardized-layer export; retain operation association and write one file per sheet.
12. **Export Re-import Validator** — reopen every output and verify expected entities, units, layers, geometry bounds, and source-to-output manifest.
13. **RPC Job Adapter** — versioned request/response schemas, progress, cancellation, timeouts, and safe error mapping.

## Geometry representation

- Use a normalized millimeter coordinate space after explicit unit resolution.
- Represent each part as an outer boundary plus zero or more interior void boundaries, associated operation paths, source provenance, and permitted transforms.
- Internal voids are topology only; they are never candidate placement zones.
- Keep original DXF entity references/handles and source file IDs through normalization and export.
- A part instance is identified by source file, source part identity, and quantity index.
- Reject or quarantine ambiguous geometry; never silently omit entities that may affect cutting or engraving.

## Library strategy

- Keep `ezdxf` as the DXF parsing/writing adapter, subject to a focused capability and version benchmark.
- Evaluate `Shapely` for polygon topology, validity, spatial predicates, and collision operations.
- Evaluate `Pyclipper` for robust integer-scaled offsets/clearance operations where benchmark and numerical tests justify it.
- Keep the geometry kernel behind LaserCalc-owned interfaces. Do not leak third-party geometry types into JSON-RPC or UI contracts.
- Do not add a dependency to the mandatory runtime set until licensing, Windows/PyInstaller packaging, performance, numerical behavior, and compatibility are verified.
- No external nesting application or opaque solver is permitted.

## Placement and optimization strategy

Start with a correctness-first heuristic baseline (for example, bottom-left / bottom-left-fill candidate placement) and benchmark it against representative irregular shapes. Add rotation candidate generation and collision checks before advanced optimization. Evaluate NFP-based candidate generation only after a prototype proves correctness and performance for the supported geometry model.

Optimization is heuristic and time-bounded. It must always return a fully validated best-known solution or a structured failure; it must never trade hard geometric constraints for a better score. Use deterministic seeds and record algorithm/configuration metadata for reproducibility.

## Hard invariants

- No part overlap.
- Configured spacing is satisfied under the selected clearance semantics.
- All placed geometry respects sheet margins and bounds.
- No placement inside another part's hole or internal void.
- Every requested quantity instance is either placed or explicitly reported as unplaced with a reason.
- Every cut/engrave path is accounted for according to the chosen operation handling mode.
- Invalid, unsupported, or ambiguous geometry is never silently dropped.
- Source files remain unchanged.
- Exported files pass re-import validation before being reported as successful.

## JSON-RPC contract principles

The exact schema is to be specified and tested before implementation. The contract must include:

- protocol and engine capability version;
- job ID and cancellation token;
- source file handles supplied by the trusted Tauri layer (not arbitrary UI filesystem paths);
- sheet dimensions, margins, spacing, tolerance, quantity, rotation/direction, clearance mode, operation mapping, and objective/runtime settings;
- structured per-file and per-part validation diagnostics;
- progress events and stage names;
- per-sheet placements, unplaced instances, metrics, and warnings;
- export mode, output handles, and validation results;
- stable error codes for invalid parameters, unsupported entities, unresolved units, invalid geometry, missing kerf, cancellation, timeout, and export verification failure.

Never accept arbitrary filesystem paths from untrusted renderer input as a substitute for Tauri-mediated file handles.

## Phase gates

- **Phase 0 — Architecture freeze:** baseline audit, decisions, ADR, contracts outline, risk register, fixtures/acceptance plan, branch isolation.
- **Phase 1 — Geometry Core:** DXF normalization, curve approximation, topology, validation, and provenance.
- **Phase 2 — Placement foundation:** transforms, rotation restrictions, spacing/clearance, collision and sheet-boundary validation.
- **Phase 3 — Single-sheet baseline:** correctness-first placement and preview payload.
- **Phase 4 — Optimization:** deterministic multi-start/local search and objective/runtime controls.
- **Phase 5 — Multi-sheet allocation:** quantity expansion, overflow sheets, and waste/sheet statistics.
- **Phase 6 — UI/RPC integration:** connect the existing V2 workspace to verified engine contracts.
- **Phase 7 — DXF export:** both export modes and re-import validation.
- **Phase 8 — QA/release qualification:** adversarial geometry, performance, real CorelDRAW files, Windows sidecar/installer, and user acceptance.

Each phase is isolated in its own reviewable commits/PRs. No merge to `main` or the integration branch without explicit user approval.

## Consequences

This design deliberately prioritizes safe, auditable geometry and deterministic correctness over early visual demonstrations or aggressive packing density. The engine will be more work than a simple rectangle packer, but it will avoid false placements, silent geometry loss, and misleading export results.
