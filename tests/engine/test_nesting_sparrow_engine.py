from __future__ import annotations

import unittest

from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.sparrow_bridge import SparrowStripResult, SparrowTransform
from lasercalc_engine.nesting.sparrow_engine import _rebuild_sheet
from lasercalc_engine.nesting.topology import ValidatedContour


def _square() -> PartGeometry:
    points = tuple(Point2D(x, y) for x, y in ((0, 0), (10, 0), (10, 10), (0, 10), (0, 0)))
    outer = ValidatedContour(
        points=points,
        area_mm2=100.0,
        bounds_mm=(0.0, 0.0, 10.0, 10.0),
        source_entity_type="LWPOLYLINE",
        source_handle="B1",
    )
    return PartGeometry(outer=outer, internal_voids=())


class SparrowMultiSheetValidationTests(unittest.TestCase):
    def test_rebuild_applies_edge_margin_and_revalidates_geometry(self) -> None:
        result = _rebuild_sheet(
            (_square(),),
            SparrowStripResult(
                strip_width_mm=10.0,
                density=1.0,
                runtime_seconds=1.0,
                transforms=(SparrowTransform(0, 0.0, 0.0, 0.0),),
            ),
            sheet_index=0,
            sheet_width_mm=20.0,
            sheet_height_mm=20.0,
            edge_margin_mm=2.0,
            spacing_mm=0.1,
        )
        self.assertIsNotNone(result)
        self.assertEqual(len(result.placements), 1)
        self.assertAlmostEqual(result.placements[0].bounds_mm[0], 2.0)
        self.assertAlmostEqual(result.placements[0].bounds_mm[1], 2.0)

    def test_rejects_strip_that_exceeds_usable_sheet_width(self) -> None:
        result = _rebuild_sheet(
            (_square(),),
            SparrowStripResult(
                strip_width_mm=17.0,
                density=0.5,
                runtime_seconds=1.0,
                transforms=(SparrowTransform(0, 0.0, 0.0, 0.0),),
            ),
            sheet_index=0,
            sheet_width_mm=20.0,
            sheet_height_mm=20.0,
            edge_margin_mm=2.0,
            spacing_mm=0.0,
        )
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
