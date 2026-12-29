# Real-World DXF Acceptance Procedure

## Purpose

Qualify the DXF import and measurement pipeline against one representative drawing exported from the workshop's actual CorelDRAW workflow. Synthetic fixtures remain useful for deterministic regression tests, but they do not establish compatibility with a real export.

## Export a safe test copy

1. Open a representative workshop design in CorelDRAW.
2. Save a separate test copy; do not overwrite the production design.
3. Keep the drawing at 1:1 scale and set the document/export units to millimeters where the export dialog supports it.
4. Preserve the original layer structure and names. Do not rename layers merely to match LaserCalc.
5. Export only the vector drawing as DXF. If the export options offer a DXF version, use a commonly supported release such as R2013; record the selected release.
6. Keep curves as vector geometry. Do not rasterize, flatten to a bitmap, or manually redraw geometry for this test.
7. Do not run the file through a nesting, repair, join, simplify, or auto-cleanup operation before exporting.
8. If the drawing contains private customer artwork, make a small representative test copy with the same kinds of entities and layer setup instead of sharing the original.

## Include representative geometry

Prefer a file that naturally contains several of these:
- straight lines and rectangles;
- circles and arcs;
- open and closed polylines, including rounded/bulged corners if used;
- Bezier curves exported as splines or equivalent DXF curves;
- repeated components or block references, if the workflow uses them;
- separate cut, score/mark, and engraving layers;
- annotation text that should not be counted as a machining path.

Do not add artificial geometry to a production file just to satisfy this list. Record which entity families are present.

## Record trusted reference values

Before exporting, record a few dimensions that can be independently checked in CorelDRAW, such as:
- one known straight segment (for example, a 100 mm calibration line);
- one circle diameter;
- one rectangle's width and height;
- one representative curve or closed outline length, if CorelDRAW reports it reliably.

Also record the expected layer names and which ones should be treated as cut, vector engraving, score/mark, or ignored. Do not use layer color alone as the operation definition.

## Acceptance checks

For the exported DXF, verify:

1. The engine reports the expected DXF version, units, and layer inventory.
2. The preview has the same overall layout and orientation as the source drawing.
3. Known dimensions match the recorded CorelDRAW references within a documented tolerance.
4. Per-layer path totals are plausible and do not double-count block references or annotations.
5. Unsupported, non-planar, or ambiguous entities appear as explicit warnings; they are not silently converted into cut paths.
6. Repeating the analysis with the same file and settings produces deterministic results.
7. The source DXF remains unchanged after analysis.

## What to send for qualification

Provide the exported DXF test copy and, in the same message, the DXF export version, intended units, the recorded reference dimensions, and the intended operation for each relevant layer. If the file cannot be shared, provide a sanitized test drawing with the same entity types and layer structure.

The DXF Engine Workstream will compare the entity inventory, unit interpretation, preview, and measured path totals against those references. Any discovered defect will be fixed with a focused regression test on the isolated feature branch, followed by the DXF Engine and full desktop CI workflows.

## Scope boundary

This procedure validates reading, preview, path measurement, diagnostics, and time-estimation inputs only. It does not authorize nesting, geometry rearrangement, geometry repair, machine control, financial calculations, or changes to the main branch.
