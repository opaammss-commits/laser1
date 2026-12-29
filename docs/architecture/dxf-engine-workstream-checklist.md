# DXF Engine Workstream Checklist

Baseline reviewed on 2026-12-29.

## Existing implementation — present on `feature/dxf-engine-planarity-guard`

- [x] Read-only DXF loading through the `ezdxf` adapter.
- [x] Input checks for extension, existence, regular-file status, empty files, and file size.
- [x] Modelspace and layer-count safety limits.
- [x] DXF version, layer metadata, extents, and `$INSUNITS` inspection.
- [x] Explicit unit override; unitless/unknown drawings are not silently treated as millimeters.
- [x] Geometry extraction and measurement for LINE, ARC, CIRCLE, LWPOLYLINE, 2D POLYLINE, ELLIPSE, and SPLINE.
- [x] Exact line/arc/circle/polyline path calculations; bounded numerical ellipse and spline calculations.
- [x] Virtual INSERT/MINSERT expansion with transforms, layer-0 inheritance, and recursion/depth safeguards.
- [x] Non-planar and unsupported geometry diagnostics rather than silent XY projection.
- [x] Explicit layer-to-operation mapping for cut, vector engraving, score, and ignore.
- [x] Vector-time estimate with feed speed, acceleration, passes, pierce delay, path-start overhead, and calibration factors.
- [x] Separate parameter-based raster-time estimate; it does not decode raster image files.
- [x] Read-only preview API with bounded output.
- [x] Tauri/Rust-to-Python sidecar integration and versioned analysis response contract.
- [x] Automated DXF engine and desktop integration workflows passed on the parent branch.
- [x] Automatic nesting is absent from the DXF feature branch; no placement, rearrangement, or geometry repair is in scope.

## Work completed on `feature/dxf-engine-completion`

- [x] Stop accepting further RPC requests after a malformed, invalid-JSON, or oversized frame.
- [x] Cancel cooperative background jobs during sidecar shutdown.
- [x] Bound worker joining with one shared shutdown deadline.
- [x] Add subprocess regression tests for malformed JSON and oversized frames followed by a valid request.
- [x] Run the new branch's DXF unit tests and full desktop CI; all jobs passed on commit `81593d5b6617096008ea569ec6c8fd33d9d9a317` (DXF Engine Tests run `52586842619`; Phase 0 Verification run `52586842468`).
- [x] Review Windows and Linux 20,000-entity benchmark artifacts.

## API boundary hardening — 2026-12-29

- [x] RPC parameters are checked as JSON objects without falsey-value coercion.
- [x] Boolean values are rejected where integer/numeric fields are required (including job limits and DXF unit overrides).
- [x] DXF analyze/preview invalid inputs and file errors return structured JSON-RPC invalid-parameter responses; regression tests verify the process remains usable afterward.
- [x] Framing rejects non-standard JSON numeric constants (NaN/Infinity) on input and refuses non-finite/non-serializable output values.
- [x] Framing regression tests cover NaN, positive Infinity, and negative Infinity in both directions.
- [x] The API review confirms the Tauri command layer delegates to the versioned sidecar contract and does not add a separate geometry interpretation or nesting path.
- [x] Final API boundary review passed: strict object params, numeric type checks, finite JSON framing, structured DXF errors, and recovery after invalid requests have regression coverage.

## Latest verification for API hardening

- [x] DXF Engine Tests passed on code commit `ab35c48b0be2ba760babb2796ae80bb9cb84a488`: run [52604715407](https://github.com/opaammss-commits/laser1/actions/runs/52604715407).
- [x] Linux contracts/frontend/Python job passed on Phase 0 run [52604715410](https://github.com/opaammss-commits/laser1/actions/runs/52604715410).
- [x] Windows Rust/sidecar and WebView2 jobs completed successfully on that same commit; full Phase 0 verification is green.

## Benchmark observations (synthetic 20,000-entity fixture)

- Windows 10 / Python 3.11.9: 20,000 source entities; 20,150 expanded/measured paths; full path measurement 11.74 s; full pipeline through vector estimate 11.83 s; Python tracemalloc peak 24.97 MB.
- Linux / Python 3.11.18: same entity/path counts; full path measurement 8.67 s; full pipeline through vector estimate 8.79 s; Python tracemalloc peak 24.97 MB.
- These are informational synthetic-fixture measurements, not a customer-file performance guarantee or a hard pass/fail threshold. 

## Latest verification (2026-12-29)

- [x] The earlier complete Phase 0 Verification run passed on commit `72c2538d91f4b14b210e2ed6a4dad11ea41597ba`, including Windows WebView2, Rust/sidecar integration, and Linux contract/build checks.
- [x] The latest DXF-specific workflow passed on commit `ab35c48b0be2ba760babb2796ae80bb9cb84a488`.
- [x] The latest full Phase 0 Verification run `52604715410` completed successfully: Windows Rust/sidecar, Windows WebView2 E2E, and Linux contracts/frontend/Python all passed.
- [x] Pull request #14 remains open and draft; no merge to `main` was performed.

## Synthetic workshop-style acceptance fixture (2026-12-29)

- [x] Generate a deterministic R2013 DXF in the automated test using ezdxf, with explicit millimeter units, seven named layers, LINE, closed LWPOLYLINE, CIRCLE, ARC, ELLIPSE, SPLINE, a scaled INSERT block, and a TEXT annotation.
- [x] Run metadata inspection, bounded preview generation, path measurement, explicit layer-operation mapping, and vector-time estimation against that generated file in one end-to-end test (`test_complex_workshop_drawing_measurement_and_preview`).
- [x] Assert the 3-4-5 mm calibration line, 10×10 mm closed profile, 2× transformed block length, unit/layer/entity metadata, finite preview coordinates, mapped operation totals, and finite positive time estimate.
- [ ] This is a synthetic workshop-style fixture, not a CorelDRAW-exported customer drawing. It validates the pipeline but does not replace validation against the actual workshop export.
- [x] Add a repeatable real-world acceptance procedure for exporting a safe CorelDRAW DXF copy, recording reference dimensions/layers, and checking units, preview, path totals, warnings, determinism, and source-file immutability (`docs/testing/dxf-real-world-acceptance.md`).

## Remaining acceptance work — external workshop qualification only

The automated DXF Engine tests and full desktop CI are green. The only remaining qualification items require a representative real-world CorelDRAW export and manual comparison; they are not outstanding code/CI tasks. The CorelDRAW export and comparison procedure is documented in [`docs/testing/dxf-real-world-acceptance.md`](../testing/dxf-real-world-acceptance.md). The actual workshop-file checks remain open until a representative DXF and trusted reference measurements are available.

- [ ] Validate at least one representative DXF exported from the workshop's actual CorelDRAW/design workflow.
- [ ] Compare entity inventory, preview, units, and path totals against a trusted CAD/reference measurement.
- [ ] Add that real-world file as a sanitized deterministic regression fixture if permitted.
- [ ] Verify a representative Windows desktop import/preview workflow manually after automated CI.
- [ ] Review any newly exposed unsupported entities or transform cases and either add tested support or document explicit diagnostics.

## Known limitations — do not misrepresent as complete

- SPLINE and ELLIPSE lengths are approximations with bounded numerical tolerances, not exact analytic values.
- The vector-time model is a simplified estimate. It does not reproduce controller look-ahead, cornering, inter-path rapid travel, or job setup; real machine timing calibration is still required.
- Raster estimation is parameter-based and separate from DXF vector geometry; raster file decoding and pixel-intensity/dithering analysis are not implemented.
- 3D/non-planar geometry and unsupported entity families are excluded from 2D laser path totals and must remain visible as warnings.
- Financial calculations and cost management are outside this workstream.

## Scope guard

No automatic nesting, sheet optimization, geometry rearrangement, snapping, joining, or repair. No UI redesign or unrelated business features. Do not merge to `main` or any other branch without explicit user authorization.
