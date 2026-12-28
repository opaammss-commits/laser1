"""Generic vector machine-time estimation from classified DXF path lengths.

This is a kinematic estimate only. It does not control a machine and does not
claim controller-specific timing accuracy.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from math import isfinite, sqrt
from typing import Any, Mapping

from lasercalc_engine.dxf.operations import (
    DxfOperationReport,
    OperationType,
)


@dataclass(frozen=True)
class VectorMachineProfile:
    """Brand-independent settings required for a first vector-time estimate."""

    operation_speeds_mm_per_min: Mapping[str, float]
    acceleration_mm_per_s2: float
    pierce_delay_seconds: Mapping[str, float] = field(default_factory=dict)
    pass_counts: Mapping[str, int] = field(default_factory=dict)
    path_start_overhead_seconds: float = 0.0
    calibration_factor: float = 1.0
    operation_calibration_factors: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class DxfPathTimeEstimate:
    source_index: int
    handle: str | None
    entity_type: str
    layer: str
    operation: str
    length_mm: float
    feed_speed_mm_per_min: float
    pass_count: int
    motion_seconds: float
    overhead_seconds: float
    total_seconds: float
    instance_path: tuple[str, ...]


@dataclass(frozen=True)
class DxfOperationTime:
    operation: str
    path_count: int
    total_seconds: float


@dataclass(frozen=True)
class DxfTimeEstimateReport:
    file_name: str
    model: str
    total_classified_paths: int
    estimated_paths: int
    total_motion_seconds: float
    total_overhead_seconds: float
    total_estimated_seconds: float
    by_operation: tuple[DxfOperationTime, ...]
    estimates: tuple[DxfPathTimeEstimate, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _positive_finite(value: float, field_name: str) -> float:
    number = float(value)
    if not isfinite(number) or number <= 0.0:
        raise ValueError(f"{field_name} must be a finite positive number")
    return number


def _nonnegative_finite(value: float, field_name: str) -> float:
    number = float(value)
    if not isfinite(number) or number < 0.0:
        raise ValueError(f"{field_name} must be a finite non-negative number")
    return number


def _start_stop_motion_seconds(
    length_mm: float,
    speed_mm_per_second: float,
    acceleration_mm_per_second2: float,
) -> float:
    """Symmetric triangular/trapezoidal move starting and ending at rest."""
    if length_mm <= 0.0:
        return 0.0
    transition_distance = speed_mm_per_second**2 / acceleration_mm_per_second2
    if length_mm <= transition_distance:
        return 2.0 * sqrt(length_mm / acceleration_mm_per_second2)
    return length_mm / speed_mm_per_second + speed_mm_per_second / acceleration_mm_per_second2


def estimate_vector_job_time(
    operation_report: DxfOperationReport,
    profile: VectorMachineProfile,
) -> DxfTimeEstimateReport:
    """Estimate mapped vector-path time using a simple start/stop motion model."""
    acceleration = _positive_finite(
        profile.acceleration_mm_per_s2,
        "acceleration_mm_per_s2",
    )
    path_start_overhead = _nonnegative_finite(
        profile.path_start_overhead_seconds,
        "path_start_overhead_seconds",
    )
    calibration = _positive_finite(
        profile.calibration_factor,
        "calibration_factor",
    )

    estimates: list[DxfPathTimeEstimate] = []
    operation_totals: dict[str, float] = defaultdict(float)
    operation_counts: dict[str, int] = defaultdict(int)
    warnings = set(operation_report.warnings)
    warnings.add(
        "Simplified estimate: assumes each measured entity starts and stops independently; "
        "excludes inter-path rapid travel, controller look-ahead/cornering, raster motion, "
        "and job setup. Calibrate against real machine jobs. Per-operation calibration "
        "multipliers are applied in addition to the global calibration factor."
    )
    total_motion = 0.0
    total_overhead = 0.0
    classified_path_count = 0

    for path in operation_report.paths:
        operation = path.operation
        if operation is None:
            if path.length_drawing_units is not None:
                warnings.add(
                    f"Path on layer {path.layer!r} is unassigned and was not time-estimated."
                )
            continue
        if operation == OperationType.IGNORE.value:
            continue
        if path.length_drawing_units is None:
            if path.warning:
                warnings.add(path.warning)
            continue
        if path.length_mm is None:
            raise ValueError(
                "Cannot estimate physical machine time while drawing units are unresolved"
            )

        classified_path_count += 1
        raw_speed = profile.operation_speeds_mm_per_min.get(operation)
        if raw_speed is None:
            raise ValueError(f"Missing feed speed for operation {operation!r}")
        speed_mm_per_min = _positive_finite(
            raw_speed,
            f"operation_speeds_mm_per_min[{operation!r}]",
        )
        speed_mm_per_second = speed_mm_per_min / 60.0

        raw_passes = profile.pass_counts.get(operation, 1)
        if isinstance(raw_passes, bool) or not isinstance(raw_passes, int) or raw_passes <= 0:
            raise ValueError(f"Pass count for operation {operation!r} must be a positive integer")
        passes = raw_passes
        pierce_delay = _nonnegative_finite(
            profile.pierce_delay_seconds.get(operation, 0.0),
            f"pierce_delay_seconds[{operation!r}]",
        )

        one_pass_motion = _start_stop_motion_seconds(
            path.length_mm,
            speed_mm_per_second,
            acceleration,
        )
        operation_calibration = _positive_finite(
            profile.operation_calibration_factors.get(operation, 1.0),
            f"operation_calibration_factors[{operation!r}]",
        )
        motion_seconds = one_pass_motion * passes * calibration * operation_calibration
        overhead_seconds = (pierce_delay + path_start_overhead) * passes
        total_seconds = motion_seconds + overhead_seconds

        estimates.append(
            DxfPathTimeEstimate(
                source_index=path.source_index,
                handle=path.handle,
                entity_type=path.entity_type,
                layer=path.layer,
                operation=operation,
                length_mm=path.length_mm,
                feed_speed_mm_per_min=speed_mm_per_min,
                pass_count=passes,
                motion_seconds=motion_seconds,
                overhead_seconds=overhead_seconds,
                total_seconds=total_seconds,
                instance_path=path.instance_path,
            )
        )
        total_motion += motion_seconds
        total_overhead += overhead_seconds
        operation_totals[operation] += total_seconds
        operation_counts[operation] += 1

    if operation_report.unassigned_layers:
        warnings.add(
            "Time estimate excludes unassigned layers: "
            + ", ".join(operation_report.unassigned_layers)
        )

    by_operation = tuple(
        DxfOperationTime(
            operation=operation,
            path_count=operation_counts[operation],
            total_seconds=operation_totals[operation],
        )
        for operation in sorted(operation_totals)
    )
    return DxfTimeEstimateReport(
        file_name=operation_report.file_name,
        model="trapezoidal_start_stop_v1",
        total_classified_paths=classified_path_count,
        estimated_paths=len(estimates),
        total_motion_seconds=total_motion,
        total_overhead_seconds=total_overhead,
        total_estimated_seconds=total_motion + total_overhead,
        by_operation=by_operation,
        estimates=tuple(estimates),
        warnings=tuple(sorted(warnings)),
    )
