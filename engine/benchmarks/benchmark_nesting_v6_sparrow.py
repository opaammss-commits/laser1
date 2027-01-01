"""Reproducible V5 vs V6 Sparrow benchmark on the same scattered-parts fixture."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.optimizer import nest_parts_optimized
from lasercalc_engine.nesting.sparrow_engine import nest_parts_sparrow_multisheet
from lasercalc_engine.nesting.topology import ValidatedContour


def part(width: float, height: float, handle: str) -> PartGeometry:
    points = (
        Point2D(0, 0), Point2D(width, 0), Point2D(width, height),
        Point2D(0, height), Point2D(0, 0),
    )
    contour = ValidatedContour(
        points=points,
        area_mm2=width * height,
        bounds_mm=(0.0, 0.0, width, height),
        source_entity_type="LWPOLYLINE",
        source_handle=handle,
    )
    return PartGeometry(outer=contour, internal_voids=())


def measure(label: str, run, parts: list[PartGeometry]) -> tuple[dict[str, object], object]:
    started = time.perf_counter()
    result = run()
    elapsed = time.perf_counter() - started
    usable = sum(sheet.usable_area_mm2 for sheet in result.sheets)
    material = sum(sheet.material_area_mm2 for sheet in result.sheets)
    return ({
        "algorithm": label,
        "total_parts": len(parts),
        "placed_parts": sum(len(sheet.placements) for sheet in result.sheets),
        "unplaced_parts": len(result.unplaced_parts),
        "sheet_count": len(result.sheets),
        "material_utilization_percent": round(material / usable * 100, 4) if usable else 0.0,
        "elapsed_seconds": round(elapsed, 6),
        "candidate_evaluations": result.candidate_evaluations,
        "validation_diagnostics": len(result.layout_diagnostics),
    }, result)


def main() -> int:
    executable = os.environ.get("LASERCALC_SPARROW_EXECUTABLE")
    if not executable or not Path(executable).is_file():
        raise RuntimeError("LASERCALC_SPARROW_EXECUTABLE must point to the pinned Sparrow binary")
    dimensions = [(11, 9), (12, 8), (3, 9), (11, 12)] * 3
    parts = [part(w, h, f"SCATTER-{i:02d}") for i, (w, h) in enumerate(dimensions)]
    options = dict(
        sheet_width_mm=20.0,
        sheet_height_mm=20.0,
        edge_margin_mm=0.0,
        spacing_mm=0.0,
        rotation_step_degrees=90.0,
        max_candidates_per_part=5000,
    )
    v5_metrics, v5_result = measure(
        "V5 multi-start + sparse-sheet-first global repack",
        lambda: nest_parts_optimized(parts, **options),
        parts,
    )
    v6_metrics, v6_result = measure(
        "V6 parallel Sparrow per-sheet optimization + feasibility-gated consolidation",
        lambda: nest_parts_sparrow_multisheet(
            parts,
            **options,
            max_merge_attempts=6,
            sparrow_time_limit_seconds=1,
            sparrow_executable=executable,
            sheet_mode="fixed",
        ),
        parts,
    )
    report = {
        "benchmark": "laserCalc-v6-sparrow-scattered-12-parts",
        "commit_sha": os.environ.get("GITHUB_SHA"),
        "fixture": "12 deterministic mixed rectangles; identical input and 20x20 mm fixed sheets",
        "results": [v5_metrics, v6_metrics],
        "v6_vs_v5": {
            "sheet_count_delta": v6_metrics["sheet_count"] - v5_metrics["sheet_count"],
            "placed_parts_delta": v6_metrics["placed_parts"] - v5_metrics["placed_parts"],
            "utilization_percentage_points": round(
                v6_metrics["material_utilization_percent"] - v5_metrics["material_utilization_percent"], 4
            ),
            "runtime_ratio": round(
                v6_metrics["elapsed_seconds"] / max(v5_metrics["elapsed_seconds"], 1e-9), 4
            ),
        },
        "note": "This deterministic synthetic fixture validates the V6 integration path only. It is not a SmartCAD comparison and is not representative of every production DXF.",
    }
    report_json = json.dumps(report, ensure_ascii=False, indent=2)
    report_path = ROOT / "engine" / "benchmarks" / "reports" / "v6-sparrow-latest.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report_json + "\n", encoding="utf-8")
    print(report_json)
    print(f"Saved benchmark report: {report_path}")
    if not v6_result.complete or v6_metrics["placed_parts"] != len(parts):
        raise AssertionError("V6 did not place and validate every scattered fixture part")
    if v6_metrics["sheet_count"] > v5_metrics["sheet_count"]:
        raise AssertionError("V6 produced more sheets than its V5 feasibility baseline")
    if v6_metrics["validation_diagnostics"] != 0:
        raise AssertionError("V6 produced independent geometry validation diagnostics")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
