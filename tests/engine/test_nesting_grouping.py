"""Provenance-aware grouping tests for V3 closed DXF contours."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting import (
    ImportedGeometryPath,
    group_closed_contours,
    normalize_dxf_entity,
)


def _imported(entity, *, source_index: int, instance_path: tuple[str, ...]):
    return ImportedGeometryPath(
        path=normalize_dxf_entity(entity, millimeters_per_unit=1, tolerance_mm=0.1),
        source_index=source_index,
        source_handle=entity.dxf.handle,
        layer=entity.dxf.layer,
        instance_path=instance_path,
    )


class NestingContourGroupingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import ezdxf
            import shapely  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("DXF and geometry test extras are not installed")
        cls.ezdxf = ezdxf

    def test_disjoint_contours_become_independent_parts(self):
        doc = self.ezdxf.new("R2013")
        msp = doc.modelspace()
        first = msp.add_lwpolyline([(0, 0), (10, 0), (10, 10), (0, 10)], close=True)
        second = msp.add_lwpolyline([(20, 0), (30, 0), (30, 10), (20, 10)], close=True)
        result = group_closed_contours([
            _imported(first, source_index=0, instance_path=()),
            _imported(second, source_index=1, instance_path=()),
        ], {"0": "CUT"})
        self.assertTrue(result.ready)
        self.assertEqual(len(result.parts), 2)
        self.assertTrue(all(not part.internal_voids for part in result.parts))

    def test_nested_contours_from_same_insert_instance_form_void(self):
        doc = self.ezdxf.new("R2013")
        msp = doc.modelspace()
        outer = msp.add_lwpolyline([(0, 0), (20, 0), (20, 20), (0, 20)], close=True)
        inner = msp.add_lwpolyline([(5, 5), (15, 5), (15, 15), (5, 15)], close=True)
        provenance = (0, ("PART_INSERT",))
        result = group_closed_contours([
            _imported(outer, source_index=0, instance_path=provenance[1]),
            _imported(inner, source_index=0, instance_path=provenance[1]),
        ], {"0": "CUT"})
        self.assertTrue(result.ready)
        self.assertEqual(len(result.parts), 1)
        self.assertEqual(len(result.parts[0].internal_voids), 1)
        self.assertAlmostEqual(result.parts[0].outer.area_mm2, 400)
        self.assertAlmostEqual(result.parts[0].internal_voids[0].area_mm2, 100)

    def test_nested_unrelated_entities_are_ambiguous_not_guessed_as_holes(self):
        doc = self.ezdxf.new("R2013")
        msp = doc.modelspace()
        outer = msp.add_lwpolyline([(0, 0), (20, 0), (20, 20), (0, 20)], close=True)
        inner = msp.add_lwpolyline([(5, 5), (15, 5), (15, 15), (5, 15)], close=True)
        result = group_closed_contours([
            _imported(outer, source_index=0, instance_path=()),
            _imported(inner, source_index=1, instance_path=()),
        ], {"0": "CUT"})
        self.assertFalse(result.ready)
        self.assertIn("ambiguous_nested_contours", {item.code for item in result.diagnostics})
        self.assertEqual(len(result.parts), 1)
        self.assertEqual(result.parts[0].internal_voids, ())

    def test_duplicate_boundaries_block_grouping(self):
        doc = self.ezdxf.new("R2013")
        msp = doc.modelspace()
        first = msp.add_lwpolyline([(0, 0), (10, 0), (10, 10), (0, 10)], close=True)
        duplicate = msp.add_lwpolyline([(0, 0), (10, 0), (10, 10), (0, 10)], close=True)
        result = group_closed_contours([
            _imported(first, source_index=0, instance_path=()),
            _imported(duplicate, source_index=1, instance_path=()),
        ], {"0": "CUT"})
        self.assertFalse(result.ready)
        self.assertIn("duplicate_contour", {item.code for item in result.diagnostics})

    def test_equal_area_overlap_and_touching_boundaries_block_grouping(self):
        for second_points in (
            [(5, 0), (15, 0), (15, 10), (5, 10)],
            [(10, 0), (20, 0), (20, 10), (10, 10)],
        ):
            with self.subTest(second_points=second_points):
                doc = self.ezdxf.new("R2013")
                msp = doc.modelspace()
                first = msp.add_lwpolyline(
                    [(0, 0), (10, 0), (10, 10), (0, 10)], close=True
                )
                second = msp.add_lwpolyline(second_points, close=True)
                result = group_closed_contours([
                    _imported(first, source_index=0, instance_path=()),
                    _imported(second, source_index=1, instance_path=()),
                ], {"0": "CUT"})
                self.assertFalse(result.ready)
                self.assertIn(
                    "touching_or_overlapping_contours",
                    {item.code for item in result.diagnostics},
                )

    def test_open_path_blocks_part_grouping(self):
        doc = self.ezdxf.new("R2013")
        line = doc.modelspace().add_line((0, 0), (10, 0))
        result = group_closed_contours([
            _imported(line, source_index=0, instance_path=()),
        ], {"0": "CUT"})
        self.assertFalse(result.ready)
        self.assertIn("open_cut_path", {item.code for item in result.diagnostics})
        self.assertEqual(result.parts, ())


if __name__ == "__main__":
    unittest.main()
