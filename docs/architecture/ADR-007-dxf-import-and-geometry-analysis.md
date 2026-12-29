# ADR-007: DXF Import and Geometry Analysis Engine

- **Status:** Proposed — implementation baseline
- **Date:** 2026-12-28
- **Scope:** DXF parsing, 2D geometry normalization, operation classification, geometric path measurement, and analysis output.
- **Explicitly out of scope:** Automatic nesting, sheet packing, part placement, rotation, material optimization, machine control, and financial calculations inside the Python sidecar.

## Context

LaserCalc already has a Python 3.11+ compute sidecar and an optional geometry dependency group. The current engine/pyproject.toml lists ezdxf, Shapely, pyclipper, svgelements, and defusedxml, but the sidecar's base dependencies remain empty. The current RPC layer is the integration boundary.

The product imports DXF files that users have already prepared in external CAD/CAM software. Imported coordinates and the existing sheet layout must remain unchanged. LaserCalc analyzes the file; it does not rearrange it.

The engine must distinguish what is known from what is ambiguous. DXF coordinate values are unitless unless drawing metadata or an explicit user choice supplies units. A layer name or color alone is not a reliable declaration of machine operation.

## Decision proposal

### 1. Primary DXF parser: ezdxf

Use **ezdxf** as the primary DXF reader, behind a LaserCalc-owned adapter.

Reasons:
- MIT license, compatible with a closed-source desktop application.
- Pure-Python core with optional compiled extensions; cross-platform and compatible with the sidecar's Python 3.11+ baseline.
- Reads ASCII and binary DXF and supports common DXF releases through AutoCAD 2018 (AC1032), with additional read-only support for older releases.
- Exposes typed entities, document header, layers, blocks, layouts, and entity attributes.
- Supports the geometry families LaserCalc needs: LINE, ARC, CIRCLE, ELLIPSE, LWPOLYLINE, POLYLINE, and SPLINE.
- Has block-reference and curve-approximation utilities that can be used selectively.

Do not expose ezdxf objects through RPC or frontend contracts. Convert supported source entities into LaserCalc-owned normalized records.

### 2. Alternatives considered

| Option | Assessment | Decision |
|---|---|---|
| ezdxf | MIT, Python-native, broad DXF read support, fits existing sidecar | Preferred |
| libdxfrw | C++17, DXF and experimental DWG paths; GPL-2.0-or-later and a native build/FFI burden | Do not adopt for this application baseline |
| LibreDWG | Primarily valuable for DWG interoperability; GPL-3.0 project and unnecessary for DXF-only scope | Do not adopt |
| dxfgrabber | Superseded by ezdxf and explicitly marked outdated by its maintainers | Reject |
| ODA File Converter / SDK | Useful as an optional external conversion path for unsupported input formats; not needed to parse ordinary DXF and adds deployment/licensing considerations | Revisit only if real customer files require it |

The product currently promises DXF input, not DWG input. Do not expand format scope pre-emptively.

## Geometry processing architecture

Use a staged pipeline with explicit boundaries:

1. **Input validation**
   - Validate file existence, size, extension, and readable DXF structure.
   - Catch parser/audit failures and return actionable diagnostics, not an unhandled exception.
   - Apply configurable limits for entity count, block recursion depth, and processing time.
   - Treat DXF content as untrusted input. Never execute embedded scripts, external references, or application-specific payloads.

2. **Document metadata**
   - Read DXF version, $INSUNITS, modelspace extents where available, and layer table.
   - Normalize all accepted linear measurements to millimeters internally.
   - If $INSUNITS is unitless/unknown, do not silently assume millimeters. Require a user-selected unit or return an explicit unresolved-unit state.
   - Preserve original coordinates and source-unit metadata in the analysis result.

3. **Entity traversal**
   - Analyze Modelspace by default.
   - Process supported block references (INSERT/MINSERT) by applying their complete transforms, including translation, rotation, and scale. Respect block definitions and prevent recursive/cyclic expansion.
   - Do not count both an INSERT and its virtual contents. Count transformed block contents exactly once per visible instance.
   - Exclude PaperSpace, dimensions, annotations, construction helpers, and non-machining entities by default; report excluded/unsupported counts.
   - Do not silently project non-planar 3D geometry onto the XY plane. Flag it as unsupported or requiring an explicit policy.

4. **Normalization**
   - Convert supported geometry into LaserCalc-owned records with stable source identity, source handle when available, entity type, layer, source units, transform context, and geometry parameters.
   - Keep native curve parameters where possible. Do not flatten every curve into thousands of line segments merely to calculate length.
   - Preserve the original drawing and coordinates; analysis must be read-only.

5. **Operation assignment**
   - Operation type is assigned by an explicit, user-configurable layer-to-operation mapping (for example: cut, vector engrave, score/mark, ignore).
   - Never infer a machine operation solely from layer color or layer-name heuristics.
   - Unmapped layers remain **Unassigned** and are surfaced for user review; they must not be silently treated as cuts.
   - Machine settings (speed, power, pass count, frequency where applicable) belong to a separate machine/material profile, not to the DXF parser.

6. **Measurement**
   - LINE: exact Euclidean segment length.
   - CIRCLE: exact circumference.
   - ARC: exact radius × included angle, with correct orientation and coordinate-system handling.
   - LWPOLYLINE/POLYLINE: sum straight segments and circular bulge segments; respect closed/open state and 2D/3D polyline mode.
   - ELLIPSE: use a numerically controlled elliptic-arc-length calculation.
   - SPLINE: use adaptive curve integration or adaptive flattening with a documented geometric error tolerance; record approximation tolerance and method.
   - INSERT/MINSERT: measure transformed child geometry, including non-uniform scaling where supported. If a transform makes a curve unsupported or ambiguous, return a diagnostic rather than a guessed length.
   - Keep path length separate from travel distance, pierce count, number of starts, and raster scan length.

7. **Analysis result**
   - Return per-layer and per-operation totals, entity counts, path-length totals, unit metadata, excluded/unsupported items, warnings, and a reproducible analysis version.
   - Keep geometry results separate from time and cost results.
   - Preserve enough provenance to trace a reported length back to source entities.

## Initial entity support policy

| DXF entity | Initial policy |
|---|---|
| LINE | Supported; exact length |
| ARC, CIRCLE | Supported; exact length |
| LWPOLYLINE | Supported; open/closed and bulge segments |
| 2D POLYLINE | Supported; bulge segments |
| 3D POLYLINE / mesh / polyface | Excluded from 2D laser path totals; diagnostic |
| ELLIPSE | Supported; numerical arc length |
| SPLINE | Supported with bounded approximation and reported tolerance |
| INSERT / MINSERT | Supported through transformed block traversal; recursion safeguards |
| POINT | Zero path length; informational count only |
| TEXT / MTEXT | Annotation only; not a cut path unless user imports converted outlines as geometry |
| DIMENSION / LEADER / MLEADER | Annotation; excluded by default |
| HATCH / MPOLYGON | Excluded from machining totals initially; do not expand hatch fill into thousands of paths implicitly |
| IMAGE / UNDERLAY / WIPEOUT | Non-vector content; excluded with diagnostic |
| XLINE / RAY | Infinite geometry; excluded |
| Proxy / unknown entity | Preserve count/type/handle in diagnostics; never guess machining geometry |

This is an initial safe support matrix, not a claim that every CAD application's DXF output has been qualified. Expand it only with fixtures and tests.

## Time-estimation boundary

The geometry engine reports measurable inputs; a separate machine-time estimator consumes them.

For vector operations, the first model should account for:
- Per-operation path length and configured feed speed.
- Number of independent paths/starts and pierce or lead-in delay where configured.
- Acceleration/deceleration and short-segment behavior, initially as a calibrated correction/model rather than pretending constant feed speed is exact.
- Pass count and machine/controller-specific overhead.
- Distinct cut, score, and vector-engrave settings.

A naive total_length / nominal_speed result may be exposed only as a clearly labelled lower-bound baseline, not as the final production-time estimate.

Raster engraving requires a separate scan model based on raster dimensions, DPI/line interval, scan speed, overscan, direction strategy, and configured power/speed. Do not estimate raster time from vector path length.

The estimator must be calibrated against real machine jobs and stopwatch/controller measurements. Do not claim Ruida/RDWorks timing parity until a representative paired sample set exists.

## Geometry dependencies

- Keep ezdxf as the only mandatory dependency for the first DXF import milestone (in the optional geometry extra).
- Do not make Shapely or pyclipper prerequisites for path-length calculation. They are not needed for exact line/arc/circle measurements and would add complexity before a validated use case exists.
- Shapely may be evaluated later for explicit geometry validity/intersection diagnostics, not for nesting or automatic repair.
- Do not add automatic snapping, deduplication, gap closing, joining, or topology repair in the initial import pipeline. Such changes can alter intended machining paths. Report suspected duplicates/gaps instead.
- Keep the current package extras unchanged until the implementation branch demonstrates which dependencies are actually used; remove unused dependencies in a separately reviewed cleanup.

## Test and acceptance plan

Build a deterministic DXF fixture suite containing:
- LINE, ARC, CIRCLE, open/closed LWPOLYLINE, positive/negative bulges, legacy 2D POLYLINE, ELLIPSE, and SPLINE.
- Multiple layers and explicit operation mappings, including an unmapped layer.
- INSERT and MINSERT with translation, rotation, uniform and non-uniform scale; nested blocks and a recursion/cycle safety case.
- Unit metadata for mm, cm, m, inch, and unitless/unknown.
- ASCII and binary DXF, plus representative older/newer DXF versions.
- Unsupported annotation, raster/image, 3D, proxy, and malformed-file cases.
- A drawing already arranged as a multi-part sheet; assert that entity coordinates and relative layout are unchanged and no placement/rotation code is invoked.

Acceptance gates:
1. Exact-geometry tests match analytically calculated lengths within a strict floating-point tolerance.
2. Approximate curves meet the documented error bound against high-resolution reference calculations.
3. Block transforms and unit conversion are verified with known fixtures.
4. Every excluded or ambiguous item is visible in diagnostics; no silent operation assignment or unit assumption.
5. Deterministic results for the same file and analysis configuration.
6. A separate import-pipeline performance benchmark measures parsing, block expansion, curve measurement, and RPC transfer independently from the existing frontend 20k-entity canvas benchmark.
7. Real-world fixture qualification is completed before claiming broad CAD compatibility.

## Implementation sequence

- **DXF-1:** Add parser adapter and document metadata/unit resolution; no time or cost estimation.
- **DXF-2:** Add normalized records and safe Modelspace/entity traversal.
- **DXF-3:** Add block/MINSERT transforms and curve measurements.
- **DXF-4:** Add layer-to-operation mapping and analysis diagnostics.
- **DXF-5:** Add deterministic fixtures, property tests, and performance benchmark.
- **DXF-6:** Design and calibrate vector/raster machine-time estimators as a separate milestone.

No implementation step in this ADR authorizes nesting, geometry rearrangement, or financial calculations in the Python sidecar.


## Implementation Progress (2026-12-28)

- **DXF-1 — metadata inspection:** Implemented in the Python sidecar package. Reads DXF version, INSUNITS, layer flags, Modelspace entity count, and valid declared extents. Enforces file-extension, existence, regular-file, empty-file, file-size, and parse checks. Unitless/unknown units remain unresolved.
- **DXF-2 — Modelspace inventory:** Implemented as a read-only inventory with stable source index/handle, entity type, layer, coordinate-system declaration, and plain-Python geometry payloads for LINE, CIRCLE, ARC, LWPOLYLINE, 2D POLYLINE, ELLIPSE, SPLINE, POINT, and INSERT. INSERTs are recorded but their block contents are not expanded.
- **DXF-3 — path measurements:** Implemented measurement for planar LINE, CIRCLE, ARC, LWPOLYLINE, 2D POLYLINE, ELLIPSE (adaptive Simpson integration), and SPLINE (bounded ezdxf flattening). Unit conversion to millimeters is provided only when source units are resolved or an explicit unit override is supplied.
- **Block traversal:** INSERT/MINSERT references are expanded virtually, including nested blocks, array instances, layer-0 inheritance, uniform/non-uniform scaling, and recursion/depth guards. Source handles and block-instance paths are retained for traceability. Non-uniformly scaled circles are measured as transformed ellipses when ezdxf can represent them.
- **DXF-4 — operation assignment:** Implemented as a separate explicit mapping API. Exact layer names can be assigned to cut, vector engrave, score, or ignore. Unmapped layers remain unassigned; stale mapping entries are warned about; layer names and colors are never used as automatic hints.
- **DXF-6 — initial vector-time estimator:** Implemented as a brand-independent profile using per-operation feed speeds, acceleration, pass counts, pierce delay, path-start overhead, and a calibration factor. It uses triangular/trapezoidal start-stop motion per measured entity.
- **Estimator limitations:** It is an initial engineering estimate, not controller-accurate timing. It explicitly excludes inter-path rapid travel, controller look-ahead/cornering, raster motion, and job setup; real machine jobs are required for calibration.
- **Initial raster-time estimator:** Implemented separately from DXF vector analysis. It accepts image pixel dimensions, X/Y DPI, scan/rapid speeds, acceleration, overscan, bidirectional mode, pass count, line overhead, and calibration factor. It estimates scan, return, and line-step motion.
- **Raster limitations:** It does not yet decode image files, model pixel-intensity power modulation/dithering, or reproduce controller-specific raster timing. Real raster jobs are required for calibration.
- **Sidecar/Tauri integration:** The Python sidecar exposes `dxf.analyze` and returns a compact summary without materializing or transmitting per-entity records. Rust exposes `SidecarSupervisor::analyze_dxf` and the Tauri `analyze_dxf` command with a dedicated 120-second RPC timeout.
- **Frontend integration:** Added a native Windows DXF file picker through `tauri-plugin-dialog` and a Persian RTL `DxfAnalysisView` that displays document metadata, entity counts, per-layer path lengths, warnings, and a unit-override workflow. Users can explicitly map each DXF layer to cut, vector engrave, score/mark, or ignore and see operation-level path totals.
- **Vector-time UI:** The analysis workspace accepts user-entered operation feed speeds (mm/s), acceleration, pass counts, pierce/start delays, and calibration factor, then displays estimated total and per-operation times. Feed speeds are converted to the engine's mm/min unit. No unverified machine defaults are supplied.
- **Raster-time UI:** Added an independent scan-time calculator using pixel width/height, X/Y DPI, scan/rapid speeds (mm/s), acceleration, overscan, bidirectional mode, pass count, line overhead, and calibration factor. It explicitly does not decode image pixels or model dithering/power modulation.
- **MSRV:** The dialog plugin is pinned to 2.0.3 to preserve the repository's Rust 1.78 minimum; that release requires Rust 1.77.2, whereas current 2.9.x requires Rust 1.94.
- **Not yet implemented:** controller-specific motion profiles, image decoding/pixel-intensity analysis, persistent machine profiles, and cost calculation. The vector and raster estimators remain simplified models and require real-job calibration. Some unsupported entities or transforms are reported as warnings rather than guessed.
- **Verification:** Latest CI run passed on Linux and Windows, including frontend lint/build, DXF metadata/entity/measurement/operation/vector-time/raster-time tests, PyInstaller Windows sidecar build, Rust core and SQLite tests, and Rust-to-Python DXF analysis, layer mapping, vector-time estimation, and raster-time estimation through the sidecar. Native dialog interaction itself still requires a manual GUI smoke test. See [GitHub Actions run](https://github.com/opaammss-commits/laser1/actions/runs/52257816786).
