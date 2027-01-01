"""Reproducible V3 source-order vs V4 multi-start/NFP nesting benchmark.

Run with:
    python tests/engine/benchmark_nesting_v4.py

This benchmark is intentionally not a SmartCAD comparison. It prints measured
local-engine results so they can be compared later using identical DXF fixtures.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting import nest_parts_multi_sheet, nest_parts_optimized
from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.topology import ValidatedContour


def _part(points: list[tuple[float, float]], handle: str) -> PartGeometry:
    if points[0] != points[-1]:
        points = [*points, points[0]]
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    area = abs(sum(
        points[index][0] * points[index + 1][1]
        - points[index + 1][0] * points[index][1]
        for index in range(len(points) - 1)
    )) / 2
    contour = ValidatedContour(
        points=tuple(Point2D(x, y) for x, y in points),
        area_mm2=area,
        bounds_mm=(min(xs), min(ys), max(xs), max(ys)),
        source_entity_type="LWPOLYLINE",
        source_handle=handle,
    )
    return PartGeometry(outer=contour, internal_voids=())


def fixtures() -> list[PartGeometry]:
    parts: list[PartGeometry] = []
    # Mixed convex rectangles.
    for index in range(8):
        width = 52 + (index * 17) % 71
        height = 34 + (index * 23) % 65
        parts.append(_part([(0, 0), (width, 0), (width, height), (0, height)], f"R{index:02d}"))
    # Concave L profiles with different notch proportions.
    for index in range(8):
        width = 95 + index * 5
        height = 75 + (index % 3) * 7
        notch_x = 28 + (index % 4) * 8
        notch_y = 22 + (index % 3) * 9
        parts.append(_part([
            (0, 0), (width, 0), (width, notch_y),
            (notch_x, notch_y), (notch_x, height), (0, height),
        ], f"L{index:02d}"))
    # Long narrow and rotated-friendly profiles.
    for index in range(8):
        length = 150 + index * 11
        width = 18 + (index % 4) * 5
        parts.append(_part([
            (0, 0), (length, 0), (length, width), (0, width),
        ], f"T{index:02d}"))
    return parts


def _metrics(result, elapsed: float) -> dict[str, float | int]:
    usable = sum(sheet.usable_area_mm2 for sheet in result.sheets)
    material = sum(sheet.material_area_mm2 for sheet in result.sheets)
    return {
        "sheets": len(result.sheets),
        "placed": sum(len(sheet.placements) for sheet in result.sheets),
        "unplaced": len(result.unplaced_parts),
        "utilization_percent": (material / usable * 100) if usable else 0.0,
        "candidate_evaluations": result.candidate_evaluations,
        "seconds": elapsed,
    }


def main() -> None:
    parts = fixtures()
    options = {
        "sheet_width_mm": 600,
        "sheet_height_mm": 900,
        "edge_margin_mm": 5,
        "spacing_mm": 1,
        "rotation_step_degrees": 90,
        "max_candidates_per_part": 2500,
    }
    started = time.perf_counter()
    baseline = nest_parts_multi_sheet(parts, **options)
    baseline_time = time.perf_counter() - started

    started = time.perf_counter()
    optimized = nest_parts_optimized(parts, max_optimization_strategies=12, **options)
    optimized_time = time.perf_counter() - started

    print("Nesting benchmark: 24 mixed convex/concave/thin parts; sheet 600x900 mm")
    print("V3 source-order:", _metrics(baseline, baseline_time))
    print("V4 NFP + multi-start:", _metrics(optimized, optimized_time))
    print("V4 complete:", optimized.complete)
    if not optimized.complete:
        print("V4 unplaced:", [(item.part_index, item.code) for item in optimized.unplaced_parts])


if __name__ == "__main__":
    main()
