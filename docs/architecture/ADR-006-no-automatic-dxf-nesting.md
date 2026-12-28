# ADR-006: No Automatic DXF Nesting

- **Status:** Accepted
- **Decision:** LaserCalc will not implement automatic DXF nesting or sheet-layout optimization.

## Context

The initial engine skeleton included a placeholder nesting solver interface. The product scope has since been narrowed: users will prepare and arrange parts in their preferred external CAD/CAM software, then import the resulting DXF into LaserCalc.

## Decision and Boundaries

LaserCalc must:

- Import and parse DXF geometry without rearranging it.
- Preserve source coordinates and the user's existing sheet layout.
- Identify supported entities, layers, and operation types (cutting and engraving).
- Calculate geometric path lengths and support machine-time estimation.
- Calculate production costs and selling-price estimates from the analyzed job.

LaserCalc must not:

- Automatically place, rotate, pack, or rearrange parts on sheets.
- Optimize material utilization or generate nesting layouts.
- Modify the imported geometry to create a new sheet arrangement.

A DXF that was already nested externally remains a valid input. The presence of multiple parts on a sheet must not trigger any automatic rearrangement.

## Implementation Consequences

- Remove the unused nesting solver package and do not add a replacement nesting engine.
- Keep geometry libraries only where required for DXF parsing, geometry analysis, path calculations, and related supported features.
- Keep DXF import/analysis, operation classification, time estimation, and cost calculation in scope.
- Any future proposal to reintroduce automatic nesting requires explicit product-scope approval.
