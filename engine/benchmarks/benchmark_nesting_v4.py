"""Reproducible V3-edge vs V4-contour-anchor nesting benchmark."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.optimizer import nest_parts_optimized
from lasercalc_engine.nesting.topology import ValidatedContour


def make_part(coords: list[tuple[float, float]], handle: str) -> PartGeometry:
    closed = coords + [coords[0]]
    points = tuple(Point2D(x, y) for x, y in closed)
    area = abs(sum(
        points[i].x_mm * points[i + 1].y_mm - points[i + 1].x_mm * points[i].y_mm
        for i in range(len(points) - 1)
    )) / 2
    xs = [point.x_mm for point in points[:-1]]
    ys = [point.y_mm for point in points[:-1]]
    contour = ValidatedContour(
        points=points,
        area_mm2=area,
        bounds_mm=(min(xs), min(ys), max(xs), max(ys)),
        source_entity_type="LWPOLYLINE",
        source_handle=handle,
    )
    return PartGeometry(outer=contour, internal_voids=())


def fixture_parts() -> list[PartGeometry]:
    templates = [
        [(0, 0), (42, 0), (42, 28), (0, 28)],
        [(0, 0), (38, 0), (38, 10), (13, 10), (13, 32), (0, 32)],
        [(0, 0), (32, 0), (32, 12), (21, 12), (21, 30), (0, 30)],
        [(0, 0), (48, 0), (40, 17), (29, 25), (8, 22)],
        [(0, 0), (58, 0), (58, 7), (0, 7)],
        [(0, 0), (12, 0), (12, 48), (0, 48)],
        [(0, 0), (30, 0), (36, 11), (28, 24), (8, 22), (0, 12)],
        [(0, 0), (24, 0), (24, 8), (16, 8), (16, 16), (8, 16), (8, 24), (0, 24)],
    ]
    parts: list[PartGeometry] = []
    for index in range(32):
        template = templates[index % len(templates)]
        scale = 0.72 + ((index * 7) % 9) * 0.07
        coords = [(x * scale, y * scale) for x, y in template]
        parts.append(make_part(coords, f"BENCH-{index:03d}"))
    return parts


def run_case(parts: list[PartGeometry], mode: str, strategies: int) -> dict[str, object]:
    started = time.perf_counter()
    result = nest_parts_optimized(
        parts,
        sheet_width_mm=180,
        sheet_height_mm=180,
        edge_margin_mm=1,
        spacing_mm=0.1,
        rotation_step_degrees=30,
        max_candidates_per_part=3000,
        max_optimization_strategies=strategies,
        max_total_candidate_evaluations=100_000,
        candidate_generation_mode=mode,
    )
    elapsed = time.perf_counter() - started
    usable = sum(sheet.usable_area_mm2 for sheet in result.sheets)
    material = sum(sheet.material_area_mm2 for sheet in result.sheets)
    return {
        "mode": mode,
        "strategies": strategies,
        "elapsed_seconds": round(elapsed, 4),
        "candidate_evaluations": result.candidate_evaluations,
        "sheet_count": len(result.sheets),
        "placed_parts": sum(len(sheet.placements) for sheet in result.sheets),
        "unplaced_parts": len(result.unplaced_parts),
        "layout_diagnostics": len(result.layout_diagnostics),
        "material_utilization_percent": round((material / usable * 100) if usable else 0.0, 4),
        "waste_percent": round(((usable - material) / usable * 100) if usable else 0.0, 4),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    parts = fixture_parts()
    report = {
        "benchmark": "nesting-v3-edge-vs-v4-contour-anchor",
        "fixture_part_count": len(parts),
        "seed": "deterministic-fixed-fixtures",
        "sheet_mm": [180, 180],
        "spacing_mm": 0.1,
        "rotation_step_degrees": 30,
        "cases": [
            run_case(parts, "edge", 5),
            run_case(parts, "contour_vertex", 5),
            run_case(parts, "contour_vertex", 9),
        ],
    }
    baseline = report["cases"][0]
    report["comparisons"] = {
        "v4_contour_5_vs_v3_edge_5": {
            "placed_parts_delta": report["cases"][1]["placed_parts"] - baseline["placed_parts"],
            "unplaced_parts_delta": report["cases"][1]["unplaced_parts"] - baseline["unplaced_parts"],
            "utilization_delta_percentage_points": round(
                report["cases"][1]["material_utilization_percent"] - baseline["material_utilization_percent"], 4
            ),
            "elapsed_ratio": round(report["cases"][1]["elapsed_seconds"] / max(baseline["elapsed_seconds"], 1e-9), 4),
        },
        "v4_contour_9_vs_v3_edge_5": {
            "placed_parts_delta": report["cases"][2]["placed_parts"] - baseline["placed_parts"],
            "unplaced_parts_delta": report["cases"][2]["unplaced_parts"] - baseline["unplaced_parts"],
            "utilization_delta_percentage_points": round(
                report["cases"][2]["material_utilization_percent"] - baseline["material_utilization_percent"], 4
            ),
            "elapsed_ratio": round(report["cases"][2]["elapsed_seconds"] / max(baseline["elapsed_seconds"], 1e-9), 4),
        },
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
