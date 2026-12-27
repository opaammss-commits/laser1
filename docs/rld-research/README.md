# RDWorks V8 (`.rld`) Compatibility Research Track

**Status:** Not Started — Awaiting real sample files.

## Policy

- Production LaserCalc **Phase 1–3** uses **DXF import and clean layered DXF export** for RDWorks V8 integration.
- `.rld` is an undocumented proprietary binary format. **Do not assume compatibility or expose `.rld` claims in the UI** until tested against real files exported from your Ruida RD6332 / RDWorks V8 setup.

## Needed Sample Set (When Ready)

1. Simple 100 × 100 mm square cut (`DXF` + matching `.rld` + RDWorks preview time + stopwatch actual time).
2. Multi-layer part (cut + vector engrave + score) with documented power/speed settings.
3. Raster engraving patch (e.g., 50 × 50 mm at 300 mm/s, known DPI).
4. Nested multi-part sheet exported from RDWorks V8.
