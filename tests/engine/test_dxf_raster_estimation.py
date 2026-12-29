"""Tests for generic raster scan-time estimation."""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.dxf.raster_estimation import (  # noqa: E402
    RasterJobInput,
    RasterMachineProfile,
    estimate_raster_job_time,
)


class RasterTimeEstimationTests(unittest.TestCase):
    def test_bidirectional_scan_dimensions_and_time(self) -> None:
        report = estimate_raster_job_time(
            RasterJobInput(
                width_pixels=1000,
                height_pixels=10,
                dpi_x=254,
                dpi_y=254,
            ),
            RasterMachineProfile(
                scan_speed_mm_per_min=6000,
                rapid_speed_mm_per_min=12000,
                acceleration_mm_per_s2=1000,
                overscan_mm=10,
                bidirectional=True,
                line_start_overhead_seconds=0.05,
            ),
        )
        self.assertAlmostEqual(report.width_mm, 100.0)
        self.assertAlmostEqual(report.height_mm, 1.0)
        self.assertAlmostEqual(report.line_interval_mm, 0.1)
        self.assertEqual(report.scan_line_count, 10)
        self.assertAlmostEqual(report.scan_distance_mm, 120.0)
        self.assertEqual(report.return_distance_mm, 0.0)
        self.assertAlmostEqual(report.scan_motion_seconds, 13.0)
        self.assertAlmostEqual(report.line_step_seconds, 0.18)
        self.assertAlmostEqual(report.overhead_seconds, 0.5)
        self.assertAlmostEqual(report.total_estimated_seconds, 13.68)
        self.assertTrue(report.warnings)

    def test_unidirectional_scan_includes_rapid_return(self) -> None:
        report = estimate_raster_job_time(
            RasterJobInput(1000, 10, 254, 254),
            RasterMachineProfile(
                scan_speed_mm_per_min=6000,
                rapid_speed_mm_per_min=12000,
                acceleration_mm_per_s2=1000,
                overscan_mm=10,
                bidirectional=False,
            ),
        )
        self.assertAlmostEqual(report.return_distance_mm, 120.0)
        self.assertAlmostEqual(report.return_motion_seconds, 7.2)
        self.assertAlmostEqual(report.total_estimated_seconds, 20.38)

    def test_pass_count_and_calibration_factor(self) -> None:
        one_pass = estimate_raster_job_time(
            RasterJobInput(100, 1, 254, 254),
            RasterMachineProfile(
                scan_speed_mm_per_min=6000,
                rapid_speed_mm_per_min=12000,
                acceleration_mm_per_s2=1000,
            ),
        )
        two_pass = estimate_raster_job_time(
            RasterJobInput(100, 1, 254, 254),
            RasterMachineProfile(
                scan_speed_mm_per_min=6000,
                rapid_speed_mm_per_min=12000,
                acceleration_mm_per_s2=1000,
                pass_count=2,
                calibration_factor=1.5,
            ),
        )
        self.assertAlmostEqual(two_pass.total_estimated_seconds, one_pass.total_estimated_seconds * 3.0)

    def test_invalid_dimensions_dpi_and_pass_count_are_rejected(self) -> None:
        profile = RasterMachineProfile(
            scan_speed_mm_per_min=6000,
            rapid_speed_mm_per_min=12000,
            acceleration_mm_per_s2=1000,
        )
        with self.assertRaises(ValueError):
            estimate_raster_job_time(RasterJobInput(0, 10, 254, 254), profile)
        with self.assertRaises(ValueError):
            estimate_raster_job_time(RasterJobInput(100, 10, 0, 254), profile)
        with self.assertRaises(ValueError):
            estimate_raster_job_time(
                RasterJobInput(100, 10, 254, 254),
                RasterMachineProfile(
                    scan_speed_mm_per_min=6000,
                    rapid_speed_mm_per_min=12000,
                    acceleration_mm_per_s2=1000,
                    pass_count=1.5,
                ),
            )
        with self.assertRaisesRegex(ValueError, "bidirectional"):
            estimate_raster_job_time(
                RasterJobInput(100, 10, 254, 254),
                RasterMachineProfile(
                    scan_speed_mm_per_min=6000,
                    rapid_speed_mm_per_min=12000,
                    acceleration_mm_per_s2=1000,
                    bidirectional="yes",  # type: ignore[arg-type]
                ),
            )


if __name__ == "__main__":
    unittest.main()
