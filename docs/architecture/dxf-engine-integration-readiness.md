# DXF Engine Integration Readiness

Reviewed against `feature/dxf-engine-planarity-guard` at commit `54d2c2b`.

## Connected desktop path

- The DXF view invokes Tauri commands for analysis and read-only geometry preview.
- Rust forwards both requests to the Python sidecar through `dxf.analyze` and `dxf.preview` JSON-RPC methods.
- The analysis result includes layer lengths, operation classification and optional vector-time estimates.
- The preview result contains bounded, flattened WCS XY paths, bounds, unit metadata and warnings. It does not modify the source drawing.
- Preview rendering is implemented in the desktop UI as an SVG. Unsupported/non-planar geometry is reported rather than silently treated as a valid 2D path.
- The Rust commands use `spawn_blocking` so file parsing does not block the async command executor.

## Contract and versioning

- The analysis response has the versioned `dxf-analysis-v1` payload.
- `packages/contracts/schemas/dxf_analysis_response.schema.json` defines the analysis response schema.
- The generated TypeScript contract exports `DxfAnalysisResponse`, which the DXF view imports.
- The preview currently has its own `dxf-preview-v1` versioned response and a local UI type. A separate generated preview schema is not currently required for the implemented read-only display path.

## Safety and scope

- Source DXF files are read-only; there is no nesting, rearranging or editing feature.
- Preview paths, points, flattening tolerance and coordinate magnitudes are bounded.
- 2D preview rejects non-planar paths and reports warnings for unsupported geometry.
- Analysis and preview both retain explicit unit metadata; unitless drawings are not silently assumed to be millimeters.
- The DXF engine test suite includes generated fixtures for entity types, units, block expansion/transforms, malformed or unsupported geometry, limits and RPC behavior.

## Automated verification

At commit `54d2c2b`:

- DXF Engine Tests workflow run `52531308527`: success.
- Phase 0 CI workflow run `52531308465`: success, including frontend/Python contracts, Windows WebView2 E2E and Rust core jobs.
- The WebView2 E2E verifies that the rendered preview contains multiple SVG paths.

These results verify synthetic/generated test drawings and the automated desktop integration path. They do not prove compatibility or measurement accuracy for a real drawing exported by the workshop's exact CorelDRAW/RDWorks workflow.

## Final readiness decision

**Implementation and automated integration are complete; one real-workshop-file validation remains.**

The final validation requires at least one representative DXF exported from the user's normal design workflow. It should include the kinds of curves, polylines, blocks and layers commonly used in the workshop. We will compare the preview, units and reported path length against the source drawing and a trusted reference measurement. If the file exposes a defect, fix it on this feature branch and rerun CI.

No automatic nesting or DXF editing is part of this scope.
