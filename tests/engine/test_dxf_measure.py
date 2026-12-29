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

    def test_uniform_scale_minsert_array_and_layer_zero_inheritance(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "arrays.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.layers.new("CUT", dxfattribs={"color": 1})
            block = doc.blocks.new("PART")
            block.add_line((0, 0), (5, 0), dxfattribs={"layer": "0"})

            scaled = doc.modelspace().add_blockref(
                "PART",
                (10, 20),
                dxfattribs={"layer": "CUT", "xscale": 2.0},
            )
            array = doc.modelspace().add_blockref(
                "PART",
                (0, 0),
                dxfattribs={"layer": "CUT"},
            )
            array.dxf.row_count = 2
            array.dxf.column_count = 3
            array.dxf.row_spacing = 20
            array.dxf.column_spacing = 30
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.entity_count, 2)
            self.assertEqual(report.expanded_entity_count, 7)
            self.assertEqual(report.measured_path_count, 7)
            self.assertAlmostEqual(report.total_length_drawing_units, 40.0)
            self.assertEqual({item.layer for item in report.measurements}, {"CUT"})
            self.assertEqual(
                sum(1 for item in report.measurements if len(item.instance_path) == 1),
                7,
            )

    def test_nested_block_and_nonuniform_circle_transform(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested-blocks.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            inner = doc.blocks.new("INNER")
            inner.add_line((0, 0), (5, 0))
            outer = doc.blocks.new("OUTER")
            outer.add_blockref("INNER", (2, 0))
            doc.modelspace().add_blockref(
                "OUTER",
                (10, 0),
                dxfattribs={"xscale": 2.0, "layer": "CUT"},
            )

            circle_block = doc.blocks.new("CIRCLE_PART")
            circle_block.add_circle((0, 0), 1.0)
            doc.modelspace().add_blockref(
                "CIRCLE_PART",
                (50, 0),
                dxfattribs={"xscale": 2.0, "yscale": 1.0, "layer": "ENGRAVE"},
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.expanded_entity_count, 2)
            line, ellipse = report.measurements
            self.assertEqual(line.instance_path, ("OUTER[0]", "INNER[0]"))
            self.assertAlmostEqual(line.length_drawing_units or 0.0, 10.0)
            self.assertEqual(ellipse.entity_type, "ELLIPSE")
            self.assertEqual(ellipse.method, "adaptive_simpson")
            self.assertAlmostEqual(ellipse.length_drawing_units or 0.0, 9.6884482, places=5)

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


    def test_2d_polyline_vec3_vertices_are_measured(self) -> None:
        """A classic 2D POLYLINE exposes Vec3 vertex locations in ezdxf."""
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2d-polyline-vec3.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            polyline = doc.modelspace().add_polyline2d(
                [(0, 0), (3, 4), (6, 4)],
                dxfattribs={"layer": "CUT"},
            )
            self.assertEqual(polyline.get_mode(), "AcDb2dPolyline")
            doc.saveas(path)

            report = measure_modelspace_paths(path)

            self.assertEqual(report.entity_count, 1)
            self.assertEqual(report.measured_path_count, 1)
            self.assertEqual(report.measurements[0].entity_type, "POLYLINE")
            self.assertIsNone(report.measurements[0].warning)
            self.assertAlmostEqual(report.total_length_drawing_units, 8.0)
            self.assertAlmostEqual(report.total_length_mm or 0.0, 8.0)
            self.assertFalse(
                any("Unable to measure POLYLINE" in warning for warning in report.warnings)
            )

    def test_3d_polyline_remains_unsupported_for_2d_laser_totals(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "3d-polyline.dxf"
            doc = ezdxf.new("R2013")
            polyline = doc.modelspace().add_polyline3d(
                [(0, 0, 0), (3, 4, 1), (6, 4, 2)],
                dxfattribs={"layer": "CUT"},
            )
            self.assertEqual(polyline.get_mode(), "AcDb3dPolyline")
            doc.saveas(path)

            report = measure_modelspace_paths(path)

            self.assertEqual(report.measured_path_count, 0)
            self.assertEqual(len(report.measurements), 1)
            self.assertIn("3D POLYLINE is not supported", report.measurements[0].warning or "")


    def test_closed_2d_polyline_includes_closing_segment(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed-2d-polyline.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            polyline = doc.modelspace().add_polyline2d(
                [(0, 0), (3, 0), (3, 4)],
                close=True,
                dxfattribs={"layer": "CUT"},
            )
            self.assertEqual(polyline.get_mode(), "AcDb2dPolyline")
            doc.saveas(path)

            report = measure_modelspace_paths(path)

            self.assertEqual(report.measured_path_count, 1)
            self.assertAlmostEqual(report.total_length_drawing_units, 12.0)
            self.assertAlmostEqual(report.total_length_mm or 0.0, 12.0)
            self.assertIsNone(report.measurements[0].warning)


    def test_2d_polyline_bulge_arc_length_is_measured(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2d-polyline-bulge.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            polyline = doc.modelspace().add_polyline2d(
                [(0, 0, 1.0), (2, 0, 0.0)],
                format="xyb",
                dxfattribs={"layer": "CUT"},
            )
            self.assertEqual(polyline.get_mode(), "AcDb2dPolyline")
            doc.saveas(path)

            report = measure_modelspace_paths(path)

            self.assertEqual(report.measured_path_count, 1)
            self.assertAlmostEqual(report.total_length_drawing_units, math.pi)
            self.assertAlmostEqual(report.total_length_mm or 0.0, math.pi)
            self.assertIsNone(report.measurements[0].warning)


    def test_clockwise_2d_polyline_bulge_has_positive_arc_length(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clockwise-2d-polyline-bulge.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.modelspace().add_polyline2d(
                [(0, 0, -1.0), (2, 0, 0.0)],
                format="xyb",
                dxfattribs={"layer": "CUT"},
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)

            self.assertEqual(report.measured_path_count, 1)
            self.assertAlmostEqual(report.total_length_drawing_units, math.pi)
            self.assertIsNone(report.measurements[0].warning)


if __name__ == "__main__":
    unittest.main()
