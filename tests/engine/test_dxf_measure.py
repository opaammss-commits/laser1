"""Tests for DXF vector path-length measurement."""
from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.dxf.measure import measure_modelspace_paths  # noqa: E402


class DxfPathMeasurementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import ezdxf  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("ezdxf geometry extra is not installed")

    def test_exact_line_circle_arc_and_bulge_polyline_lengths(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lengths.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            msp = doc.modelspace()
            msp.add_line((0, 0), (3, 4), dxfattribs={"layer": "CUT"})
            msp.add_circle((20, 20), 2, dxfattribs={"layer": "CUT"})
            msp.add_arc((30, 30), 2, 0, 90, dxfattribs={"layer": "CUT"})
            msp.add_lwpolyline(
                [(0, 0, 1.0), (10, 0, 0.0)],
                format="xyb",
                dxfattribs={"layer": "CUT"},
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            expected = 5.0 + (2.0 * math.pi * 2.0) + math.pi + (5.0 * math.pi)
            self.assertEqual(report.entity_count, 4)
            self.assertEqual(report.measured_path_count, 4)
            self.assertAlmostEqual(report.total_length_drawing_units, expected, places=9)
            self.assertAlmostEqual(report.total_length_mm or 0.0, expected, places=9)
            self.assertEqual(report.by_layer[0].layer, "CUT")
            self.assertEqual(report.by_layer[0].path_count, 4)

    def test_unitless_length_is_not_reported_as_mm_until_override(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unitless.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 0
            doc.modelspace().add_line((0, 0), (3, 4))
            doc.saveas(path)

            unresolved = measure_modelspace_paths(path)
            self.assertAlmostEqual(unresolved.total_length_drawing_units, 5.0)
            self.assertIsNone(unresolved.total_length_mm)

            resolved = measure_modelspace_paths(path, unit_override_code=4)
            self.assertAlmostEqual(resolved.total_length_mm or 0.0, 5.0)

    def test_ellipse_length_uses_adaptive_integration(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ellipse.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 4
            doc.modelspace().add_ellipse(
                center=(0, 0),
                major_axis=(2, 0),
                ratio=0.5,
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measurements[0].method, "adaptive_simpson")
            # Ramanujan's approximation for a=2, b=1 is a high-quality reference.
            h = ((2.0 - 1.0) / (2.0 + 1.0)) ** 2
            expected = math.pi * (2.0 + 1.0) * (
                1.0 + (3.0 * h) / (10.0 + math.sqrt(4.0 - 3.0 * h))
            )
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                expected,
                places=5,
            )

    def test_spline_is_approximated_and_block_geometry_is_expanded(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spline-insert.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 4
            msp = doc.modelspace()
            msp.add_spline(fit_points=[(0, 0), (1, 0), (2, 0)], degree=2)
            block = doc.blocks.new("PART")
            block.add_line((0, 0), (10, 0))
            msp.add_blockref("PART", (10, 10))
            doc.saveas(path)

            report = measure_modelspace_paths(path, spline_tolerance=0.001)
            self.assertEqual(report.measurements[0].method, "adaptive_flattening")
            self.assertAlmostEqual(report.measurements[0].length_drawing_units or 0.0, 2.0, places=3)
            self.assertEqual(report.measurements[1].entity_type, "LINE")
            self.assertAlmostEqual(report.measurements[1].length_drawing_units or 0.0, 10.0)
            self.assertEqual(report.measurements[1].instance_path, ("PART[0]",))
            self.assertEqual(report.entity_count, 2)
            self.assertEqual(report.expanded_entity_count, 2)

    def test_nonplanar_line_is_not_measured_as_a_2d_path(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nonplanar.dxf"
            doc = ezdxf.new()
            doc.modelspace().add_line((0, 0, 0), (3, 4, 1))
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measured_path_count, 0)
            self.assertIsNone(report.measurements[0].length_drawing_units)
            self.assertTrue(report.measurements[0].warning)


if __name__ == "__main__":
    unittest.main()
