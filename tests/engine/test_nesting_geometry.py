"""Tests for the first LaserCalc V3 geometry normalization slice."""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting.geometry import (  # noqa: E402
    GeometryNormalizationError,
    normalize_dxf_entity,
)


class NestingGeometryNormalizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import ezdxf  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("ezdxf geometry extra is not installed")

    def test_line_is_normalized_to_millimeters_with_provenance(self) -> None:
        import ezdxf

        doc = ezdxf.new("R2013")
        line = doc.modelspace().add_line((1, 2), (4, 6))
        result = normalize_dxf_entity(
            line, millimeters_per_unit=25.4, tolerance_mm=0.1
        )
        self.assertEqual(result.entity_type, "LINE")
        self.assertEqual(result.source_handle, line.dxf.handle)
        self.assertFalse(result.closed)
        self.assertEqual((result.points[0].x_mm, result.points[0].y_mm), (25.4, 50.8))
        self.assertAlmostEqual(result.points[-1].x_mm, 101.6)
        self.assertAlmostEqual(result.points[-1].y_mm, 152.4)

    def test_circle_is_closed_and_tighter_tolerance_adds_detail(self) -> None:
        import ezdxf

        doc = ezdxf.new("R2013")
        circle = doc.modelspace().add_circle((10, 20), 5)
        coarse = normalize_dxf_entity(
            circle, millimeters_per_unit=1, tolerance_mm=0.5
        )
        fine = normalize_dxf_entity(
            circle, millimeters_per_unit=1, tolerance_mm=0.05
        )
        self.assertTrue(coarse.closed)
        self.assertTrue(fine.closed)
        self.assertEqual(coarse.points[0], coarse.points[-1])
        self.assertEqual(fine.points[0], fine.points[-1])
        self.assertGreater(len(fine.points), len(coarse.points))
        self.assertTrue(
            all(math.isfinite(p.x_mm) and math.isfinite(p.y_mm) for p in fine.points)
        )

    def test_bulge_polyline_is_flattened_without_losing_endpoints(self) -> None:
        import ezdxf

        doc = ezdxf.new("R2013")
        polyline = doc.modelspace().add_lwpolyline(
            [(0, 0, 1.0), (10, 0, 0.0)], format="xyb"
        )
        result = normalize_dxf_entity(
            polyline, millimeters_per_unit=1, tolerance_mm=0.1
        )
        self.assertFalse(result.closed)
        self.assertEqual(result.points[0].x_mm, 0.0)
        self.assertEqual(result.points[0].y_mm, 0.0)
        self.assertAlmostEqual(result.points[-1].x_mm, 10.0)
        self.assertAlmostEqual(result.points[-1].y_mm, 0.0)
        self.assertGreater(len(result.points), 2)

    def test_constant_z_geometry_is_projected_but_tilted_geometry_is_rejected(self) -> None:
        import ezdxf

        doc = ezdxf.new("R2013")
        msp = doc.modelspace()
        flat = msp.add_line((0, 0, 7), (10, 0, 7))
        tilted = msp.add_line((0, 0, 0), (10, 0, 1))
        result = normalize_dxf_entity(
            flat, millimeters_per_unit=1, tolerance_mm=0.1
        )
        self.assertEqual(result.points[0].x_mm, 0.0)
        with self.assertRaisesRegex(GeometryNormalizationError, "Non-planar"):
            normalize_dxf_entity(
                tilted, millimeters_per_unit=1, tolerance_mm=0.1
            )

    def test_invalid_scale_tolerance_and_point_limits_are_rejected(self) -> None:
        import ezdxf

        doc = ezdxf.new("R2013")
        line = doc.modelspace().add_line((0, 0), (1, 0))
        for value in (0, -1, float("nan"), float("inf"), True):
            with self.subTest(scale=value):
                with self.assertRaises(GeometryNormalizationError):
                    normalize_dxf_entity(
                        line, millimeters_per_unit=value, tolerance_mm=0.1
                    )
            with self.subTest(tolerance=value):
                with self.assertRaises(GeometryNormalizationError):
                    normalize_dxf_entity(
                        line, millimeters_per_unit=1, tolerance_mm=value
                    )
        for limit in (1, 100_001, True, 2.5):
            with self.subTest(max_points=limit):
                with self.assertRaises(GeometryNormalizationError):
                    normalize_dxf_entity(
                        line,
                        millimeters_per_unit=1,
                        tolerance_mm=0.1,
                        max_points=limit,
                    )

    def test_point_limit_and_extreme_coordinates_are_rejected(self) -> None:
        import ezdxf

        doc = ezdxf.new("R2013")
        msp = doc.modelspace()
        circle = msp.add_circle((0, 0), 10)
        extreme = msp.add_line((0, 0), (1e15, 0))
        with self.assertRaisesRegex(GeometryNormalizationError, "point limit"):
            normalize_dxf_entity(
                circle, millimeters_per_unit=1, tolerance_mm=0.001, max_points=8
            )
        with self.assertRaisesRegex(GeometryNormalizationError, "safety limit"):
            normalize_dxf_entity(
                extreme, millimeters_per_unit=1, tolerance_mm=0.1
            )


    def test_valid_closed_contour_returns_area_bounds_and_provenance(self) -> None:
        import ezdxf
        from lasercalc_engine.nesting.geometry import normalize_dxf_entity
        from lasercalc_engine.nesting.topology import validate_closed_contour

        doc = ezdxf.new("R2013")
        entity = doc.modelspace().add_lwpolyline(
            [(0, 0), (10, 0), (10, 5), (0, 5)],
            close=True,
            dxfattribs={"layer": "CUT"},
        )
        normalized = normalize_dxf_entity(
            entity, millimeters_per_unit=1, tolerance_mm=0.1
        )
        contour = validate_closed_contour(normalized)
        self.assertAlmostEqual(contour.area_mm2, 50.0)
        self.assertEqual(contour.bounds_mm, (0.0, 0.0, 10.0, 5.0))
        self.assertEqual(contour.source_entity_type, "LWPOLYLINE")
        self.assertEqual(contour.source_handle, entity.dxf.handle)

    def test_open_and_degenerate_paths_are_rejected_as_contours(self) -> None:
        import ezdxf
        from lasercalc_engine.nesting.geometry import normalize_dxf_entity
        from lasercalc_engine.nesting.topology import (
            GeometryTopologyError,
            validate_closed_contour,
        )

        doc = ezdxf.new("R2013")
        msp = doc.modelspace()
        open_line = msp.add_line((0, 0), (10, 0))
        flat_loop = msp.add_lwpolyline(
            [(0, 0), (5, 0), (10, 0)], close=True
        )
        open_path = normalize_dxf_entity(
            open_line, millimeters_per_unit=1, tolerance_mm=0.1
        )
        degenerate_path = normalize_dxf_entity(
            flat_loop, millimeters_per_unit=1, tolerance_mm=0.1
        )
        with self.assertRaisesRegex(GeometryTopologyError, "Open paths"):
            validate_closed_contour(open_path)
        with self.assertRaises(GeometryTopologyError):
            validate_closed_contour(degenerate_path)

    def test_self_intersecting_bow_tie_is_rejected(self) -> None:
        import ezdxf
        from lasercalc_engine.nesting.geometry import normalize_dxf_entity
        from lasercalc_engine.nesting.topology import (
            GeometryTopologyError,
            validate_closed_contour,
        )

        doc = ezdxf.new("R2013")
        entity = doc.modelspace().add_lwpolyline(
            [(0, 0), (10, 10), (0, 10), (10, 0)],
            close=True,
        )
        normalized = normalize_dxf_entity(
            entity, millimeters_per_unit=1, tolerance_mm=0.1
        )
        with self.assertRaisesRegex(GeometryTopologyError, "Invalid contour topology"):
            validate_closed_contour(normalized)



if __name__ == "__main__":
    unittest.main()
