"""Reproducible DXF import/measurement benchmark.

Run from the repository root:
    python engine/benchmarks/benchmark_dxf_import.py --entities 20000

The benchmark is informational: it records stage timings and memory rather than
asserting machine-specific performance thresholds.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import sys
import tempfile
import time
import tracemalloc
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, TypeVar

ENGINE_ROOT = Path(__file__).resolve().parents[1]
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

import ezdxf

from lasercalc_engine.dxf.entities import inspect_modelspace_entities
from lasercalc_engine.dxf.measure import measure_modelspace_paths
from lasercalc_engine.dxf.metadata import inspect_dxf
from lasercalc_engine.dxf.operations import classify_layer_operations
from lasercalc_engine.dxf.raster_estimation import (
    RasterJobInput,
    RasterMachineProfile,
    estimate_raster_job_time,
)
from lasercalc_engine.dxf.time_estimation import (
    VectorMachineProfile,
    estimate_vector_job_time,
)

T = TypeVar("T")

LAYERS = ("CUT", "ENGRAVE", "SCORE", "IGNORE")
LAYER_MAPPING = {
    "CUT": "cut",
    "ENGRAVE": "vector_engrave",
    "SCORE": "score",
    "IGNORE": "ignore",
}


def _timed(function: Callable[[], T]) -> tuple[T, float]:
    started = time.perf_counter()
    value = function()
    return value, time.perf_counter() - started


def generate_synthetic_dxf(
    path: Path,
    *,
    entity_count: int = 20_000,
    seed: int = 2026,
) -> None:
    """Create a deterministic mixed-entity drawing with block references."""
    if entity_count < 10:
        raise ValueError("entity_count must be at least 10")

    rng = random.Random(seed)
    document = ezdxf.new("R2018")
    document.header["$INSUNITS"] = 4
    for index, layer_name in enumerate(LAYERS, start=1):
        document.layers.new(layer_name, dxfattribs={"color": index + 1})

    modelspace = document.modelspace()
    block = document.blocks.new("BENCH_BLOCK")
    block.add_line((0, 0), (8, 0), dxfattribs={"layer": "0"})
    block.add_circle((4, 4), 2, dxfattribs={"layer": "0"})
    block.add_arc((4, 4), 3, 0, 90, dxfattribs={"layer": "0"})
    block.add_lwpolyline(
        [(0, 0), (4, 2, 0.25), (8, 0)],
        dxfattribs={"layer": "0"},
    )

    block_instances = max(1, min(100, entity_count // 400))
    direct_entities = entity_count - block_instances
    for index in range(direct_entities):
        x = rng.uniform(0.0, 880.0)
        y = rng.uniform(0.0, 580.0)
        layer = LAYERS[index % len(LAYERS)]
        kind = index % 100

        if kind < 45:
            modelspace.add_line(
                (x, y),
                (x + rng.uniform(1.0, 20.0), y + rng.uniform(1.0, 20.0)),
                dxfattribs={"layer": layer},
            )
        elif kind < 65:
            modelspace.add_circle(
                (x, y),
                rng.uniform(0.5, 8.0),
                dxfattribs={"layer": layer},
            )
        elif kind < 80:
            modelspace.add_arc(
                (x, y),
                rng.uniform(1.0, 8.0),
                rng.uniform(0.0, 90.0),
                rng.uniform(180.0, 360.0),
                dxfattribs={"layer": layer},
            )
        elif kind < 95:
            modelspace.add_lwpolyline(
                [
                    (x, y, 0.0),
                    (x + 5.0, y + 3.0, 0.2),
                    (x + 12.0, y + 1.0, 0.0),
                    (x + 15.0, y + 8.0, 0.0),
                ],
                close=(index % 2 == 0),
                dxfattribs={"layer": layer},
            )
        else:
            modelspace.add_spline(
                fit_points=[
                    (x, y),
                    (x + 4.0, y + 8.0),
                    (x + 9.0, y - 4.0),
                    (x + 14.0, y + 2.0),
                ],
                dxfattribs={"layer": layer},
            )

    for index in range(block_instances):
        modelspace.add_blockref(
            "BENCH_BLOCK",
            (rng.uniform(0.0, 880.0), rng.uniform(0.0, 580.0)),
            dxfattribs={
                "layer": LAYERS[index % len(LAYERS)],
                "xscale": 1.0 + (index % 3) * 0.1,
                "yscale": 1.0 + (index % 2) * 0.15,
                "rotation": float(index % 360),
            },
        )

    document.saveas(path)


def _compact_rpc_payload(report: Any, operation_report: Any, time_report: Any) -> dict[str, Any]:
    return {
        "analysis_version": "dxf-analysis-v1",
        "file_name": report.file_name,
        "dxf_version": report.dxf_version,
        "unit": asdict(report.unit),
        "entity_count": report.entity_count,
        "expanded_entity_count": report.expanded_entity_count,
        "measured_path_count": report.measured_path_count,
        "total_length_mm": report.total_length_mm,
        "by_layer": [asdict(item) for item in report.by_layer],
        "operation_summary": {
            "assigned_layers": list(operation_report.assigned_layers),
            "unassigned_layers": list(operation_report.unassigned_layers),
            "by_operation": [asdict(item) for item in operation_report.by_operation],
        },
        "vector_time_estimate": {
            "total_classified_paths": time_report.total_classified_paths,
            "estimated_paths": time_report.estimated_paths,
            "total_estimated_seconds": time_report.total_estimated_seconds,
            "by_operation": [asdict(item) for item in time_report.by_operation],
            "warnings": list(time_report.warnings),
        },
        "warnings": list(operation_report.warnings),
    }


def run_benchmark(*, entity_count: int = 20_000, seed: int = 2026) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="lasercalc-dxf-benchmark-") as directory:
        dxf_path = Path(directory) / "synthetic-20k.dxf"
        _, fixture_generation_seconds = _timed(
            lambda: generate_synthetic_dxf(
                dxf_path,
                entity_count=entity_count,
                seed=seed,
            )
        )

        _, parse_seconds = _timed(lambda: ezdxf.readfile(dxf_path))
        metadata, metadata_seconds = _timed(lambda: inspect_dxf(dxf_path))
        inventory, inventory_seconds = _timed(
            lambda: inspect_modelspace_entities(dxf_path)
        )

        compact_report, compact_measurement_seconds = _timed(
            lambda: measure_modelspace_paths(
                dxf_path,
                include_measurements=False,
            )
        )

        tracemalloc.start()
        full_report, full_measurement_seconds = _timed(
            lambda: measure_modelspace_paths(
                dxf_path,
                include_measurements=True,
            )
        )
        _current_bytes, peak_memory_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        operation_report, operation_classification_seconds = _timed(
            lambda: classify_layer_operations(full_report, LAYER_MAPPING)
        )
        vector_profile = VectorMachineProfile(
            operation_speeds_mm_per_min={
                "cut": 1_200.0,
                "vector_engrave": 2_400.0,
                "score": 1_800.0,
            },
            acceleration_mm_per_s2=1_000.0,
            pierce_delay_seconds={"cut": 0.1},
            pass_counts={"cut": 1, "vector_engrave": 1, "score": 1},
            path_start_overhead_seconds=0.01,
            calibration_factor=1.0,
        )
        time_report, vector_estimation_seconds = _timed(
            lambda: estimate_vector_job_time(operation_report, vector_profile)
        )

        raster_job = RasterJobInput(
            width_pixels=2_000,
            height_pixels=1_000,
            dpi_x=300.0,
            dpi_y=300.0,
        )
        raster_profile = RasterMachineProfile(
            scan_speed_mm_per_min=12_000.0,
            rapid_speed_mm_per_min=18_000.0,
            acceleration_mm_per_s2=1_000.0,
        )
        _raster_report, raster_estimation_seconds = _timed(
            lambda: estimate_raster_job_time(raster_job, raster_profile)
        )

        payload = _compact_rpc_payload(
            compact_report,
            operation_report,
            time_report,
        )
        serialized, rpc_serialization_seconds = _timed(
            lambda: json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        )

        return {
            "benchmark": "lasercalc-dxf-import-v1",
            "seed": seed,
            "requested_modelspace_entities": entity_count,
            "file_size_bytes": dxf_path.stat().st_size,
            "source_entity_count": metadata.modelspace_entity_count,
            "inventory_record_count": inventory.modelspace_entity_count,
            "expanded_entity_count": compact_report.expanded_entity_count,
            "measured_path_count": compact_report.measured_path_count,
            "serialized_rpc_bytes": len(serialized.encode("utf-8")),
            "python_tracemalloc_peak_bytes": peak_memory_bytes,
            "environment": {
                "python": platform.python_version(),
                "ezdxf": ezdxf.__version__,
                "os": platform.platform(),
                "processor": platform.processor(),
                "logical_cpu_count": os.cpu_count(),
            },
            "timings_seconds": {
                "fixture_generation": fixture_generation_seconds,
                "raw_ezdxf_parse": parse_seconds,
                "metadata_inspection_including_parse": metadata_seconds,
                "entity_inventory_including_parse": inventory_seconds,
                "compact_path_measurement_including_parse": compact_measurement_seconds,
                "full_path_measurement_including_parse": full_measurement_seconds,
                "operation_classification": operation_classification_seconds,
                "vector_time_estimation": vector_estimation_seconds,
                "raster_time_estimation": raster_estimation_seconds,
                "compact_rpc_json_serialization": rpc_serialization_seconds,
            },
            "pipeline_seconds_with_measurements_and_vector_estimate": (
                full_measurement_seconds
                + operation_classification_seconds
                + vector_estimation_seconds
                + rpc_serialization_seconds
            ),
            "limitations": [
                "Synthetic fixture; not a substitute for real customer DXF files.",
                "Timings are informational and have no pass/fail threshold.",
                "tracemalloc reports Python allocations, not total process RSS.",
                "RPC serialization measures the compact summary, not pipe scheduling latency.",
                "Raster estimate uses synthetic dimensions and is not part of DXF parsing.",
            ],
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entities", type=int, default=20_000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    result = run_benchmark(entity_count=args.entities, seed=args.seed)
    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
