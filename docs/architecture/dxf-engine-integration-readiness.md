# DXF Engine Integration Readiness

Reviewed against `feature/dxf-engine-planarity-guard` after the 75-test DXF engine suite passed.

## Current integration path

The DXF analysis path is already connected end to end at the command/RPC level:

1. `src/components/DxfAnalysisView.tsx` invokes the Tauri command `analyze_dxf`.
2. `apps/desktop/src-tauri/src/commands/mod.rs` forwards the file path, optional unit override, layer mapping, and vector machine profile.
3. `SidecarSupervisor::analyze_dxf` sends the `dxf.analyze` JSON-RPC method.
4. `engine/lasercalc_engine/rpc/server.py` calls `measure_modelspace_paths`, optionally classifies layers and estimates vector time, then returns a compact JSON object.
5. `tests/engine/test_rpc.py` launches the actual Python sidecar subprocess and verifies the analysis response, layer operation summary, vector estimate, invalid parameters, and clean shutdown.

The Rust supervisor gives DXF analysis a 120-second RPC timeout. Python and Rust use the same 4-byte big-endian length-prefixed UTF-8 JSON frame format, with a 16 MiB frame cap.

## Contract and versioning status

- The response currently includes `analysis_version: "dxf-analysis-v1"`.
- The common RPC envelope and sidecar ping have JSON Schemas and generated TypeScript/Python/Rust definitions.
- There is **no dedicated JSON Schema for the DXF analysis request/response yet**. The UI's `DxfAnalysisSummary` is currently declared locally in `DxfAnalysisView.tsx`, rather than imported from generated contracts.
- Therefore the runtime response version exists, but the DXF payload's field-level contract is not yet enforced by the shared schema generator/tests.

## Preview status

- The DXF view currently displays file metadata, entity counts, layer lengths, operation classification and time estimates.
- No actual DXF geometry preview renderer or preview RPC payload was found in the reviewed UI path. The inventory/measurement engine can inspect geometry, but that is not equivalent to a rendered preview.
- A read-only preview remains a separate integration task. It must not rewrite, rearrange, or nest the source drawing.

## Test-data status

The engine suite contains generated and synthetic DXF drawings covering entity types, units, block transforms, R12/R2018 compatibility, large flat drawings and nested block expansion. The performance checks added in this branch are synthetic deterministic fixtures. No claim is made that a representative DXF exported from the user's actual RDWorks/CorelDRAW workflow has been validated.

## Readiness decision

**The analysis engine is connected to the desktop command/RPC path, but this DXF Engine workstream is not fully integration-complete.**

Remaining before calling the desktop integration complete:

1. Add a dedicated versioned DXF analysis request/response schema and consume its generated TypeScript type in the UI.
2. Implement and test a read-only geometry preview in the desktop UI.
3. Validate with at least one real, representative DXF exported from the workshop's design workflow, including a large file if available.

No automatic nesting or DXF editing is part of this scope.
