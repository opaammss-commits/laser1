"""Phase 8 deterministic bounded-load and geometry-integrity qualification."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting import (
    nest_parts_multi_sheet,
    nest_parts_optimized,
    validate_placement_candidate,
)
from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.topology import ValidatedContour


def _part(width: float, height: float, handle: str) -> PartGeometry:
    points = (
        Point2D(0.0, 0.0),
        Point2D(width, 0.0),
        Point2D(width, height),
        Point2D(0.0, height),
        Point2D(0.0, 0.0),
    )
    contour = ValidatedContour(
        points=points,
        area_mm2=width * height,
        bounds_mm=(0.0, 0.0, width, height),
        source_entity_type="LWPOLYLINE",
        source_handle=handle,
    )
    return PartGeometry(outer=contour, internal_voids=())


class NestingPhase8StressTests(unittest.TestCase):
    def test_bounded_multi_sheet_load_is_deterministic_and_geometry_valid(self):
        parts = [
            _part(8 + (index % 5), 7 + ((index * 3) % 6), f"QA-{index:02d}")
            for index in range(24)
        ]
        settings = {
            "sheet_width_mm": 100.0,
            "sheet_height_mm": 100.0,
            "edge_margin_mm": 1.0,
            "spacing_mm": 0.5,
            "rotation_step_degrees": 90.0,
            "max_candidates_per_part": 300,
            "max_optimization_strategies": 3,
            "max_total_candidate_evaluations": 5000,
        }

        first = nest_parts_optimized(parts, **settings)
        second = nest_parts_optimized(parts, **settings)

        self.assertEqual(first, second, "same input/settings must produce identical output")
        self.assertEqual(first.layout_diagnostics, ())
        self.assertLessEqual(first.candidate_evaluations, 5000)

        placed_handles = []
        for sheet in first.sheets:
            for index, placed in enumerate(sheet.placements):
                placed_handles.append(placed.source_part.outer.source_handle)
                peers = tuple(
                    item for peer_index, item in enumerate(sheet.placements)
                    if peer_index != index
                )
                validation = validate_placement_candidate(
                    placed,
                    sheet_bounds=sheet.usable_bounds,
                    spacing_mm=settings["spacing_mm"],
                    placed_parts=peers,
                )
                self.assertTrue(validation.valid, validation.diagnostics)

        unplaced_handles = [parts[item.part_index].outer.source_handle for item in first.unplaced_parts]
        self.assertEqual(sorted(placed_handles + unplaced_handles), sorted(
            item.outer.source_handle for item in parts
        ), "every requested part must be placed or explicitly reported as unplaced")
        self.assertEqual(len(placed_handles), len(set(placed_handles)))
        self.assertGreaterEqual(len(first.sheets), 1)


    def test_internal_void_is_never_used_as_available_sheet_area(self):
        outer = ValidatedContour(
            points=(
                Point2D(0, 0), Point2D(40, 0), Point2D(40, 40),
                Point2D(0, 40), Point2D(0, 0),
            ),
            area_mm2=1600.0,
            bounds_mm=(0.0, 0.0, 40.0, 40.0),
            source_entity_type="LWPOLYLINE",
            source_handle="OWNER",
        )
        void = ValidatedContour(
            points=(
                Point2D(5, 5), Point2D(35, 5), Point2D(35, 35),
                Point2D(5, 35), Point2D(5, 5),
            ),
            area_mm2=900.0,
            bounds_mm=(5.0, 5.0, 35.0, 35.0),
            source_entity_type="LWPOLYLINE",
            source_handle="VOID",
        )
        owner = PartGeometry(outer=outer, internal_voids=(void,))
        small = _part(5.0, 5.0, "MUST-NOT-ENTER-VOID")

        result = nest_parts_multi_sheet(
            [owner, small],
            sheet_width_mm=42.0,
            sheet_height_mm=42.0,
            edge_margin_mm=1.0,
            spacing_mm=0.0,
            rotation_step_degrees=90.0,
        )

        # The smaller part may be placed on a newly allocated sheet, but it
        # must never share the owner's sheet or occupy the owner's internal void.
        self.assertTrue(result.complete)
        self.assertEqual(len(result.sheets), 2)
        self.assertEqual(len(result.sheets[0].placements), 1)
        self.assertEqual(len(result.sheets[1].placements), 1)
        self.assertEqual(
            result.sheets[0].placements[0].source_part.outer.source_handle,
            "OWNER",
        )
        self.assertEqual(
            result.sheets[1].placements[0].source_part.outer.source_handle,
            "MUST-NOT-ENTER-VOID",
        )
        self.assertEqual(result.unplaced_parts, ())


if __name__ == "__main__":
    unittest.main()
