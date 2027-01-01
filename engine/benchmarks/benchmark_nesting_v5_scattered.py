"""Reproducible V5 benchmark for the reported 10–15 scattered-parts scenario."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.optimizer import estimate_sheet_lower_bound, nest_parts_optimized
from lasercalc_engine.nesting.placement_engine import nest_parts_multi_sheet
from lasercalc_engine.nesting.topology import ValidatedContour


def part(width: float, height: float, handle: str) -> PartGeometry:
    points = (Point2D(0, 0), Point2D(width, 0), Point2D(width, height),
              Point2D(0, height), Point2D(0, 0))
    contour = ValidatedContour(
        points=points, area_mm2=width * height,
        bounds_mm=(0.0, 0.0, width, height),
        source_entity_type="LWPOLYLINE", source_handle=handle,
    )
    return PartGeometry(outer=contour, internal_voids=())


def measure(label: str, run, parts: list[PartGeometry]) -> dict[str, object]:
    started = time.perf_counter()
    result = run()
    elapsed = time.perf_counter() - started
    usable = sum(sheet.usable_area_mm2 for sheet in result.sheets)
    material = sum(sheet.material_area_mm2 for sheet in result.sheets)
    envelope_waste = 0.0
    for sheet in result.sheets:
        if not sheet.placements:
            continue
        min_x = min(item.bounds_mm[0] for item in sheet.placements)
        min_y = min(item.bounds_mm[1] for item in sheet.placements)
        max_x = max(item.bounds_mm[2] for item in sheet.placements)
        max_y = max(item.bounds_mm[3] for item in sheet.placements)
        envelope_waste += max(
            0.0,
            (max_x - min_x) * (max_y - min_y) - sheet.material_area_mm2,
        )
    return {
        "algorithm": label,
        "total_parts": len(parts),
        "placed_parts": sum(len(sheet.placements) for sheet in result.sheets),
        "unplaced_parts": len(result.unplaced_parts),
        "sheet_count": len(result.sheets),
        "material_utilization_percent": round(material / usable * 100, 4) if usable else 0.0,
        "bounding_envelope_waste_mm2": round(envelope_waste, 4),
        "elapsed_seconds": round(elapsed, 6),
        "candidate_evaluations": result.candidate_evaluations,
        "validation_diagnostics": len(result.layout_diagnostics),
    }


def main() -> int:
    dimensions = [(11, 9), (12, 8), (3, 9), (11, 12)] * 3
    parts = [part(w, h, f"SCATTER-{i:02d}") for i, (w, h) in enumerate(dimensions)]
    options = dict(
        sheet_width_mm=20, sheet_height_mm=20, edge_margin_mm=0,
        spacing_mm=0, rotation_step_degrees=90, max_candidates_per_part=5000,
    )
    baseline = measure("V4-compatible source-order greedy", lambda: nest_parts_multi_sheet(parts, **options), parts)
    optimized = measure("V5 multi-start + sparse-sheet-first global repack", lambda: nest_parts_optimized(parts, **options), parts)
    report = {
        "benchmark": "laserCalc-v5-scattered-12-parts",
        "fixture": "12 deterministic parts; four mixed shapes repeated three times",
        "area_lower_bound": estimate_sheet_lower_bound(
            parts, sheet_width_mm=20, sheet_height_mm=20, edge_margin_mm=0,
        ),
        "results": [baseline, optimized],
        "improvement": {
            "sheet_count_delta": optimized["sheet_count"] - baseline["sheet_count"],
            "placed_parts_delta": optimized["placed_parts"] - baseline["placed_parts"],
            "utilization_percentage_points": round(
                optimized["material_utilization_percent"] - baseline["material_utilization_percent"], 4
            ),
            "bounding_envelope_waste_delta_mm2": round(
                optimized["bounding_envelope_waste_mm2"] - baseline["bounding_envelope_waste_mm2"], 4
            ),
            "runtime_ratio": round(
                optimized["elapsed_seconds"] / max(baseline["elapsed_seconds"], 1e-9), 4
            ),
        },
        "note": "The V5 pass fully reinserts all parts from scratch, starting with parts from the least-filled seed sheet. This is a bounded consolidation heuristic, not proof of a global optimum or representative of every production DXF.",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if optimized["unplaced_parts"] != 0:
        raise AssertionError("V5 scattered-parts benchmark left parts unplaced")
    if optimized["sheet_count"] >= baseline["sheet_count"]:
        raise AssertionError("V5 did not reduce sheet count on the deterministic scattered-parts fixture")
    if optimized["validation_diagnostics"] != 0:
        raise AssertionError("V5 produced layout validation diagnostics")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
