"""Isolated adapter for the pinned Sparrow 0.3.0 command-line optimizer.

This module deliberately does not replace LaserCalc's final geometry validator.
Sparrow receives only each part's outer contour (never its internal voids), and
its returned transforms must be mapped back to LaserCalc geometry and validated
before they can become a user-visible or exportable layout.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.placement_config import generate_rotation_angles


class SparrowError(RuntimeError):
    """Sparrow could not produce a trustworthy strip result."""


@dataclass(frozen=True, slots=True)
class SparrowTransform:
    part_index: int
    rotation_degrees: float
    offset_x_mm: float
    offset_y_mm: float


@dataclass(frozen=True, slots=True)
class SparrowStripResult:
    strip_width_mm: float
    density: float
    runtime_seconds: float
    transforms: tuple[SparrowTransform, ...]


def _finite_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SparrowError(f"Sparrow output {field} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise SparrowError(f"Sparrow output {field} must be finite")
    return result


def build_sparrow_instance(
    parts: Sequence[PartGeometry],
    *,
    strip_height_mm: float,
    spacing_mm: float,
    rotation_step_degrees: float,
    instance_name: str = "lasercalc_v6",
) -> dict[str, Any]:
    """Build the exact Sparrow/jagua-rs 1.0 external SPP input contract."""
    height = _finite_number(strip_height_mm, "strip_height_mm")
    spacing = _finite_number(spacing_mm, "min_item_separation")
    if height <= 0:
        raise SparrowError("Strip height must be greater than zero")
    if spacing < 0:
        raise SparrowError("Part spacing cannot be negative")
    if not parts:
        raise SparrowError("At least one part is required")

    angles = list(generate_rotation_angles(rotation_step_degrees))
    if not angles:
        raise SparrowError("Rotation policy produced no permitted angles")

    items: list[dict[str, Any]] = []
    for index, part in enumerate(parts):
        points = part.outer.points
        if len(points) > 1 and (
            math.isclose(points[0].x_mm, points[-1].x_mm, abs_tol=1e-9)
            and math.isclose(points[0].y_mm, points[-1].y_mm, abs_tol=1e-9)
        ):
            points = points[:-1]
        if len(points) < 3:
            raise SparrowError(f"Part {index} has fewer than three outer vertices")
        coordinates = []
        for point in points:
            x = _finite_number(point.x_mm, f"part[{index}].x")
            y = _finite_number(point.y_mm, f"part[{index}].y")
            coordinates.append([x, y])
        items.append({
            "id": index,
            "demand": 1,
            "orientation": {"rotation": {"mode": "discrete", "angles": angles}},
            # Deliberately solid: inner contours are not passed to Sparrow.
            "shape": {"type": "simple_polygon", "data": coordinates},
        })

    return {
        "name": "".join(ch for ch in instance_name if ch.isalnum() or ch in "-_")[:48] or "lasercalc_v6",
        "min_item_separation": spacing,
        "items": items,
        "strip_height": height,
    }


def parse_sparrow_output(payload: dict[str, Any], expected_parts: int) -> SparrowStripResult:
    if not isinstance(payload, dict) or not isinstance(payload.get("solution"), dict):
        raise SparrowError("Sparrow output is missing its solution object")
    solution = payload["solution"]
    layout = solution.get("layout")
    if not isinstance(layout, dict) or not isinstance(layout.get("placed_items"), list):
        raise SparrowError("Sparrow output is missing solution.layout.placed_items")

    transforms: list[SparrowTransform] = []
    seen: set[int] = set()
    for record in layout["placed_items"]:
        if not isinstance(record, dict):
            raise SparrowError("Sparrow returned a malformed placed-item record")
        part_id = record.get("item_id")
        if isinstance(part_id, bool) or not isinstance(part_id, int) or not 0 <= part_id < expected_parts:
            raise SparrowError("Sparrow returned an unknown item ID")
        if part_id in seen:
            raise SparrowError(f"Sparrow returned duplicate item ID {part_id}")
        seen.add(part_id)
        transform = record.get("transformation")
        if not isinstance(transform, dict):
            raise SparrowError(f"Sparrow item {part_id} has no transformation")
        if transform.get("reflected", False):
            raise SparrowError("Unexpected reflection in Sparrow result; LaserCalc does not permit reflection")
        translation = transform.get("translation")
        if not isinstance(translation, list) or len(translation) != 2:
            raise SparrowError(f"Sparrow item {part_id} has an invalid translation")
        rotation = _finite_number(transform.get("rotation"), "transformation.rotation")
        x = _finite_number(translation[0], "transformation.translation.x")
        y = _finite_number(translation[1], "transformation.translation.y")
        transforms.append(SparrowTransform(part_id, rotation % 360.0, x, y))

    if len(seen) != expected_parts:
        missing = sorted(set(range(expected_parts)) - seen)
        raise SparrowError(f"Sparrow did not place every requested part; missing IDs: {missing[:12]}")

    width = _finite_number(solution.get("strip_width"), "solution.strip_width")
    density = _finite_number(solution.get("density"), "solution.density")
    runtime = _finite_number(solution.get("run_time_sec", 0), "solution.run_time_sec")
    if width <= 0 or not 0.0 <= density <= 1.00001 or runtime < 0:
        raise SparrowError("Sparrow returned invalid strip metrics")
    transforms.sort(key=lambda item: item.part_index)
    return SparrowStripResult(width, density, runtime, tuple(transforms))


def run_sparrow_strip(
    parts: Sequence[PartGeometry],
    *,
    strip_height_mm: float,
    spacing_mm: float,
    rotation_step_degrees: float,
    time_limit_seconds: int = 8,
    seed: int = 0,
    workers: int | None = None,
    executable: str | Path | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> SparrowStripResult:
    """Run Sparrow in an isolated temporary directory and parse its JSON result."""
    configured = executable or os.environ.get("LASERCALC_SPARROW_EXECUTABLE")
    candidates = []
    if configured:
        candidates.append(Path(configured).expanduser())
    executable_name = "sparrow.exe" if os.name == "nt" else "sparrow"
    candidates.append(Path(sys.executable).resolve().parent / executable_name)
    candidates.append(Path(__file__).resolve().parents[2] / ".tools" / "sparrow" / "bin" / executable_name)
    binary = next((candidate for candidate in candidates if candidate.is_file()), candidates[0] if candidates else Path(executable_name))
    if not binary.is_file():
        raise SparrowError(
            "The Sparrow V6 optimizer executable is not installed. "
            "Rebuild the Windows installer with the V6 Sparrow component."
        )
    binary = binary.resolve()
    if isinstance(time_limit_seconds, bool) or not isinstance(time_limit_seconds, int) or not 1 <= time_limit_seconds <= 3600:
        raise SparrowError("Sparrow time limit must be an integer between 1 and 3600 seconds")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise SparrowError("Sparrow seed must be a non-negative integer")
    if workers is not None and (isinstance(workers, bool) or not isinstance(workers, int) or workers < 1):
        raise SparrowError("Sparrow workers must be a positive integer")

    instance = build_sparrow_instance(
        parts,
        strip_height_mm=strip_height_mm,
        spacing_mm=spacing_mm,
        rotation_step_degrees=rotation_step_degrees,
    )
    name = instance["name"]
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="lasercalc-v6-sparrow-") as temp:
        root = Path(temp)
        input_path = root / "instance.json"
        input_path.write_text(json.dumps(instance, separators=(",", ":"), allow_nan=False), encoding="utf-8")
        command = [str(binary), "--input", str(input_path), "--global-time", str(time_limit_seconds), "--rng-seed", str(seed), "--early-termination"]
        if workers is not None:
            command.extend(["--workers", str(workers)])
        process = subprocess.Popen(
            command,
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        def stop_process() -> None:
            if process.poll() is not None:
                return
            try:
                process.terminate()
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
            except OSError:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=2)

        while process.poll() is None:
            try:
                should_cancel = cancel_check is not None and cancel_check()
            except BaseException:
                # Operator acceptance can raise through the cooperative stop
                # callback; never leave the native worker running in that case.
                stop_process()
                raise
            if should_cancel:
                stop_process()
                raise SparrowError("Sparrow optimization was cancelled")
            if time.monotonic() - started > time_limit_seconds + 30:
                stop_process()
                raise SparrowError("Sparrow exceeded its hard process timeout")
            time.sleep(0.05)
        stderr = process.stderr.read() if process.stderr is not None else ""
        if process.stderr is not None:
            process.stderr.close()
        if process.returncode != 0:
            raise SparrowError(f"Sparrow exited with code {process.returncode}: {stderr[-2000:]}")
        output_path = root / "output" / f"final_{name}.json"
        if not output_path.is_file():
            raise SparrowError("Sparrow exited successfully but did not produce its final JSON solution")
        try:
            output = json.loads(output_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SparrowError(f"Could not read Sparrow's final JSON: {exc}") from exc
        return parse_sparrow_output(output, len(parts))
