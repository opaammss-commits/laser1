# Nesting V3 — Phase 0 Dependency and CI Findings

Date: 2026-12-31
Branch: `qa/nesting-v3-phase-0`

## Existing repository facts

- `engine/pyproject.toml` currently targets Python >=3.11.
- The mandatory engine dependencies are empty. DXF/geometry dependencies are optional under the `geometry` extra.
- The current optional geometry list includes `ezdxf`, `shapely`, `pyclipper`, `svgelements`, and `defusedxml`.
- The current Windows CI job successfully installs engine build dependencies and packages the Python sidecar as an onedir bundle on the inspected QA candidate.
- The current sidecar is already integrated with Tauri and uses framed JSON-RPC 2.0.
- The inspected CI run `52834878791` passed `rust-core-windows`, `contracts-frontend-python`, and `Dependency vulnerability audit`; `windows-webview2-e2e` failed one existing business workflow test: “Order payment was not reflected in the order list” at `tests/e2e/business-workflow.spec.mjs:62`. This is unrelated to Nesting and must be tracked separately, not “fixed” by changing nesting code.
- The matching offline Windows installer run `52834878744` succeeded. This does not replace the failing WebView2 acceptance gate.

## Dependency license and role review

| Package | Intended role | Declared license | Phase 0 decision |
|---|---|---|---|
| ezdxf | DXF parsing, entity access, writing and preservation adapter | MIT | Retain as the primary DXF adapter candidate; verify required entity round trips and output fidelity in Phase 1/7. |
| Shapely | Planar topology, validity checks, spatial predicates and collision operations | BSD-3-Clause; GEOS dependency is LGPL-2.1 | Keep as the leading topology candidate; include GEOS and bundled binary/license notices in the final distribution review. |
| Pyclipper | Robust integer-scaled polygon offsets and clipping | Pyclipper MIT; underlying Clipper library Boost Software License 1.0 | Keep as an optional offset candidate; benchmark precision, scaling and Windows packaging before adoption. |
| svgelements | SVG parsing/geometry helper | MIT (verify exact version metadata before use) | Not required for the initial DXF-only nesting scope; do not add unless a concrete conversion need is approved. |
| defusedxml | Hardened XML parsing | PSF-style license (verify exact pinned distribution metadata before shipping) | Not required for initial DXF-only scope unless an XML/SVG import path is explicitly added. |

Primary license references:
- ezdxf project documentation and package metadata: https://ezdxf.readthedocs.io/en/stable/ and https://pypi.org/project/ezdxf/
- Shapely project and GEOS licensing: https://github.com/shapely/shapely and https://shapely.readthedocs.io/en/stable/
- Pyclipper project license: https://github.com/fonttools/pyclipper/blob/main/LICENSE and project README.

## Compatibility and packaging constraints

- The engine targets Python 3.11+, while current upstream packages may add newer Python and GEOS requirements over time. Pin a tested compatible range instead of using an unbounded latest release.
- Shapely wheels bundle or depend on GEOS components depending on platform/build. The PyInstaller onedir build must be inspected for all GEOS DLLs and their license notices.
- Pyclipper uses compiled extensions. Verify Windows x64 wheels and PyInstaller collection before making it a runtime dependency.
- Do not make any geometry package mandatory for ordinary DXF analysis until the nesting feature is explicitly invoked; avoid increasing startup and installer footprint for users who do not use Nesting.
- Preserve offline operation. No network calls, remote solvers, telemetry, or cloud geometry processing are permitted in the nesting execution path.
- A dependency is accepted only after: license inventory, pinned version, Python 3.11 compatibility, Windows x64 wheel availability, PyInstaller onedir inclusion, clean-machine sidecar smoke test, and benchmark evidence.

## Preliminary algorithm evaluation plan

1. Implement and validate geometry normalization before measuring optimizer quality.
2. Establish a simple deterministic bottom-left / bottom-left-fill baseline on valid polygons.
3. Compare rotation-step candidate generation and collision checking against exhaustive small fixtures.
4. Evaluate NFP candidate generation only as an optimization of candidate search, not as the source of truth for collision validation.
5. Use a hard final validator independent of the optimizer to reject overlaps, spacing violations, sheet-boundary violations, and invalid transforms.
6. Benchmark across shape complexity, quantity, angle increment, and runtime budget. Report solution quality and elapsed time; never claim a guaranteed global optimum.

## CI issue to keep separate

Run `52834878791` shows the current Windows WebView2 business workflow failure:
- failing assertion: order payment is not reflected in the order list;
- failing spec: `tests/e2e/business-workflow.spec.mjs`, line 62;
- Rust/core and frontend/Python contract jobs passed;
- installer workflow `52834878744` passed.

This issue predates Nesting V3 work and is outside the Phase 0 Nesting source scope. It remains a repository-level validation blocker and should be fixed in its owning business/UI integration workstream. Do not alter business logic in this Nesting branch to mask it.

## Proposed stable nesting error-code catalogue

| Code | Symbol | Meaning / expected UI handling |
|---:|---|---|
| -32010 | NESTING_INVALID_JOB | Request structure or settings are invalid; show field-level validation. |
| -32011 | NESTING_FILE_UNAVAILABLE | Tauri-issued file token is missing, expired, or unreadable; request re-selection. |
| -32012 | NESTING_UNRESOLVED_UNITS | DXF units are absent/unsupported and no explicit override exists; require user unit selection. |
| -32013 | NESTING_UNSUPPORTED_ENTITY | One or more entities cannot be safely normalized; list entity/layer diagnostics and do not silently drop them. |
| -32014 | NESTING_INVALID_GEOMETRY | Open, self-intersecting, degenerate, non-planar, or ambiguous contour prevents safe placement. |
| -32015 | NESTING_MISSING_KERF | Toolpath-centerline clearance selected without required kerf/offset data. |
| -32016 | NESTING_NO_VALID_PLACEMENT | No valid placement exists under the current sheet, margin, spacing, rotation and clearance constraints. |
| -32017 | NESTING_CANCELLED | User cancelled the active job; return partial diagnostics only, never present a partial result as complete. |
| -32018 | NESTING_EXPORT_VERIFICATION_FAILED | Export was written but re-import validation failed; mark output invalid and do not report success. |

The numeric assignments are reserved for the Nesting V1 contract and must be treated as stable once the runtime API ships. JSON-RPC standard errors remain reserved for framing, malformed JSON, invalid requests, unknown methods, invalid top-level params, and internal failures.

## QA branch lockfile automation

The repository's `.github/workflows/lockfiles.yml` runs on every `qa/**` push and regenerates the Python and Rust lockfiles. The Phase 0 branch therefore received an automatic `Cargo.lock` refresh (64 changed lines across transitive dependency version/checksum references). No dependency manifest or application source was changed by this workstream. This generated lockfile refresh is disclosed in PR #21 and is not a Nesting dependency selection.
