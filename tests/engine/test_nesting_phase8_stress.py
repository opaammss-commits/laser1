"""Phase 8 deterministic bounded-load and geometry-integrity qualification."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting import (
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


if __name__ == "__main__":
    unittest.main()
