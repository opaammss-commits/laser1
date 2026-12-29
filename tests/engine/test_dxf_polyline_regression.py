"""Regression coverage for classic POLYLINE DXF mode and Vec3 elevation."""
from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.dxf.measure import measure_modelspace_paths  # noqa: E402


class ClassicPolylineRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import ezdxf  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("ezdxf geometry extra is not installed")

    def test_2d_polyline_vec3_vertices_are_measured(self) -> None:
        import ezdxf
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2d-polyline-vec3.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            entity = doc.modelspace().add_polyline2d([(0, 0), (3, 4), (6, 4)], dxfattribs={"layer": "CUT"})
            self.assertEqual(entity.get_mode(), "AcDb2dPolyline")
            doc.saveas(path)
            report = measure_modelspace_paths(path)
        self.assertEqual(report.measured_path_count, 1)
        self.assertAlmostEqual(report.total_length_drawing_units, 8.0)
        self.assertIsNone(report.measurements[0].warning)

    def test_3d_polyline_is_not_counted_as_xy_path(self) -> None:
        import ezdxf
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "3d-polyline.dxf"
            doc = ezdxf.new("R2013")
            entity = doc.modelspace().add_polyline3d([(0, 0, 0), (3, 4, 1), (6, 4, 2)])
            self.assertEqual(entity.get_mode(), "AcDb3dPolyline")
            doc.saveas(path)
            report = measure_modelspace_paths(path)
        self.assertEqual(report.measured_path_count, 0)
        self.assertIn("3D POLYLINE is not supported", report.measurements[0].warning or "")

    def test_closed_2d_polyline_includes_closing_segment(self) -> None:
        import ezdxf
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed-polyline.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.modelspace().add_polyline2d([(0, 0), (3, 0), (3, 4)], close=True, dxfattribs={"layer": "CUT"})
            doc.saveas(path)
            report = measure_modelspace_paths(path)
        self.assertEqual(report.measured_path_count, 1)
        self.assertAlmostEqual(report.total_length_drawing_units, 12.0)

    def test_positive_and_negative_bulges_have_positive_arc_length(self) -> None:
        import ezdxf
        with tempfile.TemporaryDirectory() as tmp:
            for index, bulge in enumerate((1.0, -1.0)):
                path = Path(tmp) / f"bulge-{index}.dxf"
                doc = ezdxf.new("R2013")
                doc.header["$INSUNITS"] = 4
                doc.modelspace().add_polyline2d(
                    [(0, 0, bulge), (2, 0, 0.0)], format="xyb", dxfattribs={"layer": "CUT"}
                )
                doc.saveas(path)
                report = measure_modelspace_paths(path)
                self.assertEqual(report.measured_path_count, 1)
                self.assertAlmostEqual(report.total_length_drawing_units, math.pi)
                self.assertIsNone(report.measurements[0].warning)


if __name__ == "__main__":
    unittest.main()
