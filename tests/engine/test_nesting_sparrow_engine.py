from __future__ import annotations

import os
import unittest

from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry, PartOperationPath
from lasercalc_engine.nesting.sparrow_bridge import SparrowStripResult, SparrowTransform
from lasercalc_engine.nesting.sparrow_engine import _rebuild_sheet, _shrink_layout_to_contents, nest_parts_sparrow_multisheet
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

    def test_auto_sheet_mode_crops_to_part_envelope_plus_edge_margin(self) -> None:
        full_bed_layout = _rebuild_sheet(
            (_square(),),
            SparrowStripResult(
                strip_width_mm=10.0,
                density=1.0,
                runtime_seconds=1.0,
                transforms=(SparrowTransform(0, 0.0, 0.0, 0.0),),
            ),
            sheet_index=0,
            sheet_width_mm=600.0,
            sheet_height_mm=900.0,
            edge_margin_mm=1.0,
            spacing_mm=0.1,
        )
        self.assertIsNotNone(full_bed_layout)
        cropped = _shrink_layout_to_contents(
            full_bed_layout,
            edge_margin_mm=1.0,
            bed_width_mm=600.0,
            bed_height_mm=900.0,
            spacing_mm=0.1,
        )
        self.assertAlmostEqual(cropped.usable_bounds.width_mm, 10.0)
        self.assertAlmostEqual(cropped.usable_bounds.height_mm, 10.0)
        self.assertAlmostEqual(cropped.placements[0].bounds_mm[0], 1.0)
        self.assertAlmostEqual(cropped.placements[0].bounds_mm[1], 1.0)

    @unittest.skipUnless(
        os.environ.get("LASERCALC_SPARROW_EXECUTABLE"),
        "Sparrow executable is supplied by the V6 native CI workflow",
    )
    def test_real_sparrow_multisheet_engine_runs_and_auto_sizes(self) -> None:
        result = nest_parts_sparrow_multisheet(
            (_square(), _square()),
            sheet_width_mm=30.0,
            sheet_height_mm=20.0,
            edge_margin_mm=1.0,
            spacing_mm=0.1,
            rotation_step_degrees=90.0,
            max_merge_attempts=0,
            sparrow_time_limit_seconds=2,
            sparrow_executable=os.environ["LASERCALC_SPARROW_EXECUTABLE"],
            sheet_mode="auto",
            max_optimization_strategies=1,
            max_total_candidate_evaluations=1000,
        )
        self.assertTrue(result.complete)
        self.assertEqual(sum(len(sheet.placements) for sheet in result.sheets), 2)
        self.assertGreaterEqual(len(result.sheets), 1)
        for sheet in result.sheets:
            self.assertLessEqual(sheet.usable_bounds.width_mm, 30.0)
            self.assertLessEqual(sheet.usable_bounds.height_mm, 20.0)

    def test_rejects_operation_path_outside_sheet_margin(self) -> None:
        base = _square()
        outside_operation = PartOperationPath(
            operation="VECTOR_ENGRAVE",
            points=(Point2D(20.0, 20.0), Point2D(21.0, 20.0)),
            closed=False,
            source_handle="OP1",
            source_layer="ENGRAVE",
        )
        part_with_outside_operation = PartGeometry(
            outer=base.outer,
            internal_voids=(),
            operation_paths=(outside_operation,),
        )
        result = _rebuild_sheet(
            (part_with_outside_operation,),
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
        self.assertIsNone(result)

    @unittest.skipUnless(
        os.environ.get("LASERCALC_SPARROW_EXECUTABLE"),
        "Sparrow executable is supplied by the V6 native CI workflow",
    )
    def test_real_sparrow_reoptimizes_multiple_sheets_in_parallel(self) -> None:
        def square9(handle: str) -> PartGeometry:
            points = tuple(Point2D(x, y) for x, y in ((0, 0), (9, 0), (9, 9), (0, 9), (0, 0)))
            outer = ValidatedContour(
                points=points,
                area_mm2=81.0,
                bounds_mm=(0.0, 0.0, 9.0, 9.0),
                source_entity_type="LWPOLYLINE",
                source_handle=handle,
            )
            return PartGeometry(outer=outer, internal_voids=())

        result = nest_parts_sparrow_multisheet(
            (square9("P1"), square9("P2")),
            sheet_width_mm=12.0,
            sheet_height_mm=12.0,
            edge_margin_mm=1.0,
            spacing_mm=0.1,
            rotation_step_degrees=90.0,
            max_merge_attempts=0,
            sparrow_time_limit_seconds=1,
            sparrow_executable=os.environ["LASERCALC_SPARROW_EXECUTABLE"],
            sheet_mode="fixed",
            max_optimization_strategies=1,
            max_total_candidate_evaluations=1000,
        )
        self.assertTrue(result.complete)
        self.assertEqual(len(result.sheets), 2)
        self.assertEqual(sum(len(sheet.placements) for sheet in result.sheets), 2)


if __name__ == "__main__":
    unittest.main()
