"""Generic raster scan-time estimate from image dimensions and machine profile.

This module estimates scan motion only; it does not decode image pixels or
infer laser power from pixel intensity.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite, sqrt
from typing import Any


@dataclass(frozen=True)
class RasterJobInput:
    width_pixels: int
    height_pixels: int
    dpi_x: float
    dpi_y: float


@dataclass(frozen=True)
class RasterMachineProfile:
    scan_speed_mm_per_min: float
    rapid_speed_mm_per_min: float
    acceleration_mm_per_s2: float
    overscan_mm: float = 0.0
    bidirectional: bool = True
    pass_count: int = 1
    line_start_overhead_seconds: float = 0.0
    calibration_factor: float = 1.0


@dataclass(frozen=True)
class RasterTimeEstimateReport:
    model: str
    width_mm: float
    height_mm: float
    line_interval_mm: float
    scan_line_count: int
    scan_distance_mm: float
    return_distance_mm: float
    scan_motion_seconds: float
    return_motion_seconds: float
    line_step_seconds: float
    overhead_seconds: float
    total_estimated_seconds: float
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _positive(value: float, name: str) -> float:
    number = float(value)
    if not isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} must be a finite positive number")
    return number


def _nonnegative(value: float, name: str) -> float:
    number = float(value)
    if not isfinite(number) or number < 0.0:
        raise ValueError(f"{name} must be a finite non-negative number")
    return number


def _move_seconds(distance_mm: float, speed_mm_per_second: float, acceleration: float) -> float:
    if distance_mm <= 0.0:
        return 0.0
    transition_distance = speed_mm_per_second**2 / acceleration
    if distance_mm <= transition_distance:
        return 2.0 * sqrt(distance_mm / acceleration)
    return distance_mm / speed_mm_per_second + speed_mm_per_second / acceleration


def estimate_raster_job_time(
    job: RasterJobInput,
    profile: RasterMachineProfile,
) -> RasterTimeEstimateReport:
    """Estimate raster scan time from pixel dimensions, DPI, and motion settings."""
    if (
        isinstance(job.width_pixels, bool)
        or not isinstance(job.width_pixels, int)
        or job.width_pixels <= 0
    ):
        raise ValueError("width_pixels must be a positive integer")
    if (
        isinstance(job.height_pixels, bool)
        or not isinstance(job.height_pixels, int)
        or job.height_pixels <= 0
    ):
        raise ValueError("height_pixels must be a positive integer")

    dpi_x = _positive(job.dpi_x, "dpi_x")
    dpi_y = _positive(job.dpi_y, "dpi_y")
    scan_speed = _positive(
        profile.scan_speed_mm_per_min,
        "scan_speed_mm_per_min",
    ) / 60.0
    rapid_speed = _positive(
        profile.rapid_speed_mm_per_min,
        "rapid_speed_mm_per_min",
    ) / 60.0
    acceleration = _positive(
        profile.acceleration_mm_per_s2,
        "acceleration_mm_per_s2",
    )
    if not isinstance(profile.bidirectional, bool):
        raise ValueError("bidirectional must be a boolean")
    overscan = _nonnegative(profile.overscan_mm, "overscan_mm")
    line_overhead = _nonnegative(
        profile.line_start_overhead_seconds,
        "line_start_overhead_seconds",
    )
    calibration = _positive(profile.calibration_factor, "calibration_factor")
    if (
        isinstance(profile.pass_count, bool)
        or not isinstance(profile.pass_count, int)
        or profile.pass_count <= 0
    ):
        raise ValueError("pass_count must be a positive integer")

    width_mm = job.width_pixels * 25.4 / dpi_x
    line_interval = 25.4 / dpi_y
    height_mm = job.height_pixels * line_interval
    scan_line_count = job.height_pixels
    scan_distance = width_mm + 2.0 * overscan
    return_distance = 0.0 if profile.bidirectional else scan_distance

    one_scan = _move_seconds(scan_distance, scan_speed, acceleration)
    one_return = _move_seconds(return_distance, rapid_speed, acceleration)
    one_line_step = _move_seconds(line_interval, rapid_speed, acceleration)
    transitions = max(scan_line_count - 1, 0)

    scan_seconds = one_scan * scan_line_count * profile.pass_count
    return_seconds = one_return * transitions * profile.pass_count
    step_seconds = one_line_step * transitions * profile.pass_count
    overhead_seconds = (
        line_overhead * scan_line_count * profile.pass_count
    )
    motion_seconds = (
        scan_seconds + return_seconds + step_seconds
    ) * calibration
    total = motion_seconds + overhead_seconds

    warnings = (
        "Simplified raster estimate: assumes one scan per pixel row and constant "
        "scan/rapid speeds with start-stop acceleration. Excludes image dithering, "
        "pixel-intensity power modulation, controller-specific bidirectional timing, "
        "and job setup. Calibrate against real raster jobs.",
    )
    return RasterTimeEstimateReport(
        model="raster_scan_start_stop_v1",
        width_mm=width_mm,
        height_mm=height_mm,
        line_interval_mm=line_interval,
        scan_line_count=scan_line_count,
        scan_distance_mm=scan_distance,
        return_distance_mm=return_distance,
        scan_motion_seconds=scan_seconds * calibration,
        return_motion_seconds=return_seconds * calibration,
        line_step_seconds=step_seconds * calibration,
        overhead_seconds=overhead_seconds,
        total_estimated_seconds=total,
        warnings=warnings,
    )
