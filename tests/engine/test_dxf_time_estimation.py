"""Tests for generic vector motion-time estimation."""
from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.dxf.measure import measure_modelspace_paths  # noqa: E402
from lasercalc_engine.dxf.operations import classify_layer_operations  # noqa: E402
from lasercalc_engine.dxf.time_estimation import (  # noqa: E402
    VectorMachineProfile,
    estimate_vector_job_time,
)


class DxfVectorTimeEstimationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import ezdxf  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("ezdxf geometry extra is not installed")

    def _operation_report(self, root: str, *, length: float = 100.0):
        import ezdxf

        path = Path(root) / "time-estimate.dxf"
        doc = ezdxf.new("R2013")
        doc.header["$INSUNITS"] = 4
        doc.layers.new("CUT", dxfattribs={"color": 1})
        doc.layers.new("IGNORE", dxfattribs={"color": 3})
        msp = doc.modelspace()
        msp.add_line((0, 0), (length, 0), dxfattribs={"layer": "CUT"})
        msp.add_line((0, 10), (length, 10), dxfattribs={"layer": "IGNORE"})
        doc.saveas(path)
        measured = measure_modelspace_paths(path)
        return classify_layer_operations(
            measured,
            {"CUT": "cut", "IGNORE": "ignore"},
        )

    def test_trapezoidal_motion_and_per_pass_overhead(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            operations = self._operation_report(tmp)
            profile = VectorMachineProfile(
                operation_speeds_mm_per_min={"cut": 6000},
                acceleration_mm_per_s2=1000,
                pierce_delay_seconds={"cut": 0.5},
                pass_counts={"cut": 2},
                path_start_overhead_seconds=0.1,
            )
            report = estimate_vector_job_time(operations, profile)
            self.assertEqual(report.model, "trapezoidal_start_stop_v1")
            self.assertEqual(report.estimated_paths, 1)
            self.assertAlmostEqual(report.total_motion_seconds, 2.2)
            self.assertAlmostEqual(report.total_overhead_seconds, 1.2)
            self.assertAlmostEqual(report.total_estimated_seconds, 3.4)
            self.assertEqual(report.by_operation[0].operation, "cut")

    def test_operation_specific_calibration_overrides_global_factor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            operations = self._operation_report(tmp)
            report = estimate_vector_job_time(
                operations,
                VectorMachineProfile(
                    operation_speeds_mm_per_min={"cut": 6000},
                    acceleration_mm_per_s2=1000,
                    calibration_factor=2.0,
                    operation_calibration_factors={"cut": 1.25},
                ),
            )
            # 100 mm at 100 mm/s with 1000 mm/s²: 1.1 s; 2.0 × 1.25 calibration.
            self.assertAlmostEqual(report.total_motion_seconds, 2.75)
            self.assertAlmostEqual(report.total_estimated_seconds, 2.75)

    def test_invalid_operation_calibration_factor_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            operations = self._operation_report(tmp)
            with self.assertRaisesRegex(ValueError, "operation_calibration_factors"):
                estimate_vector_job_time(
                    operations,
                    VectorMachineProfile(
                        operation_speeds_mm_per_min={"cut": 6000},
                        acceleration_mm_per_s2=1000,
                        operation_calibration_factors={"cut": 0.0},
                    ),
                )

    def test_short_path_uses_triangular_acceleration_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            operations = self._operation_report(tmp, length=1.0)
            report = estimate_vector_job_time(
                operations,
                VectorMachineProfile(
                    operation_speeds_mm_per_min={"cut": 6000},
                    acceleration_mm_per_s2=1000,
                ),
            )
            self.assertAlmostEqual(
                report.total_motion_seconds,
                2.0 * math.sqrt(1.0 / 1000.0),
                places=9,
            )

    def test_ignore_and_unassigned_layers_are_not_estimated(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unassigned.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 4
            doc.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "UNMAPPED"})
            doc.modelspace().add_line((0, 10), (10, 10), dxfattribs={"layer": "SKIP"})
            doc.saveas(path)
            operations = classify_layer_operations(
                measure_modelspace_paths(path),
                {"SKIP": "ignore"},
            )
            report = estimate_vector_job_time(
                operations,
                VectorMachineProfile(
                    operation_speeds_mm_per_min={"cut": 1000},
                    acceleration_mm_per_s2=500,
                ),
            )
            self.assertEqual(report.estimated_paths, 0)
            self.assertEqual(report.total_estimated_seconds, 0.0)
            self.assertTrue(any("UNMAPPED" in warning for warning in report.warnings))

    def test_unsupported_path_warning_is_preserved(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unsupported-path.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 4
            doc.modelspace().add_line(
                (0, 0, 0),
                (10, 0, 1),
                dxfattribs={"layer": "CUT"},
            )
            doc.saveas(path)
            operations = classify_layer_operations(
                measure_modelspace_paths(path),
                {"CUT": "cut"},
            )
            report = estimate_vector_job_time(
                operations,
                VectorMachineProfile(
                    operation_speeds_mm_per_min={"cut": 1000},
                    acceleration_mm_per_s2=500,
                ),
            )
            self.assertEqual(report.estimated_paths, 0)
            self.assertTrue(any("Non-planar LINE" in warning for warning in report.warnings))

    def test_non_integer_pass_count_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            operations = self._operation_report(tmp)
            with self.assertRaisesRegex(ValueError, "positive integer"):
                estimate_vector_job_time(
                    operations,
                    VectorMachineProfile(
                        operation_speeds_mm_per_min={"cut": 1000},
                        acceleration_mm_per_s2=500,
                        pass_counts={"cut": 1.5},
                    ),
                )

    def test_unresolved_units_and_missing_speed_are_rejected(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unknown-units.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 0
            doc.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "CUT"})
            doc.saveas(path)
            operations = classify_layer_operations(
                measure_modelspace_paths(path),
                {"CUT": "cut"},
            )
            profile = VectorMachineProfile(
                operation_speeds_mm_per_min={"cut": 1000},
                acceleration_mm_per_s2=500,
            )
            with self.assertRaisesRegex(ValueError, "units are unresolved"):
                estimate_vector_job_time(operations, profile)

            resolved = classify_layer_operations(
                measure_modelspace_paths(path, unit_override_code=4),
                {"CUT": "cut"},
            )
            with self.assertRaisesRegex(ValueError, "Missing feed speed"):
                estimate_vector_job_time(
                    resolved,
                    VectorMachineProfile(
                        operation_speeds_mm_per_min={},
                        acceleration_mm_per_s2=500,
                    ),
                )


if __name__ == "__main__":
    unittest.main()
