"""V5 regression coverage for the reported 10–15 scattered-part sheet inflation."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting.optimizer import _objective, estimate_sheet_lower_bound, nest_parts_optimized
from lasercalc_engine.nesting.placement_engine import NestingResult, SheetLayout, nest_parts_multi_sheet
from lasercalc_engine.nesting.placement_config import build_sheet_usable_bounds
from lasercalc_engine.nesting.placement_geometry import transform_part_geometry
from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.topology import ValidatedContour


def make_part(width: float, height: float, handle: str, hole: tuple[float, float, float, float] | None = None) -> PartGeometry:
    pts = (Point2D(0, 0), Point2D(width, 0), Point2D(width, height),
           Point2D(0, height), Point2D(0, 0))
    contour = ValidatedContour(
        points=pts, area_mm2=width * height,
        bounds_mm=(0.0, 0.0, width, height),
        source_entity_type="LWPOLYLINE", source_handle=handle,
    )
    voids = ()
    if hole is not None:
        x1, y1, x2, y2 = hole
        hole_points = (Point2D(x1, y1), Point2D(x2, y1), Point2D(x2, y2),
                       Point2D(x1, y2), Point2D(x1, y1))
        voids = (ValidatedContour(
            points=hole_points,
            area_mm2=(x2 - x1) * (y2 - y1),
            bounds_mm=(x1, y1, x2, y2),
            source_entity_type="LWPOLYLINE",
            source_handle=f"{handle}-VOID",
        ),)
    return PartGeometry(outer=contour, internal_voids=voids)


def make_polygon_part(coords: tuple[tuple[float, float], ...], handle: str) -> PartGeometry:
    points = tuple(Point2D(x, y) for x, y in coords)
    if points[0] != points[-1]:
        points = points + (points[0],)
    area = abs(sum(
        points[i].x_mm * points[i + 1].y_mm - points[i + 1].x_mm * points[i].y_mm
        for i in range(len(points) - 1)
    )) / 2
    xs = [point.x_mm for point in points[:-1]]
    ys = [point.y_mm for point in points[:-1]]
    contour = ValidatedContour(
        points=points,
        area_mm2=area,
        bounds_mm=(min(xs), min(ys), max(xs), max(ys)),
        source_entity_type="LWPOLYLINE",
        source_handle=handle,
    )
    return PartGeometry(outer=contour, internal_voids=())


class V5ScatteredPartsRegressionTests(unittest.TestCase):
    def setUp(self):
        shapes = [(11, 9), (12, 8), (3, 9), (11, 12)]
        self.parts = [
            make_part(w, h, f"SCATTER-{i:02d}")
            for i, (w, h) in enumerate(shapes * 3)
        ]
        self.settings = dict(
            sheet_width_mm=20, sheet_height_mm=20,
            edge_margin_mm=0, spacing_mm=0,
            rotation_step_degrees=90,
            max_candidates_per_part=5000,
        )

    def test_lower_bound_is_conservative_and_nonzero(self):
        lower = estimate_sheet_lower_bound(
            self.parts, sheet_width_mm=20, sheet_height_mm=20,
            edge_margin_mm=0,
        )
        self.assertGreaterEqual(lower, 1)
        self.assertLessEqual(lower, len(self.parts))

    def test_optimizer_strictly_reduces_sheets_on_scattered_regression_case(self):
        baseline = nest_parts_multi_sheet(self.parts, **self.settings)
        optimized = nest_parts_optimized(self.parts, **self.settings)
        self.assertEqual(len(baseline.unplaced_parts), 0)
        self.assertEqual(len(optimized.unplaced_parts), 0)
        self.assertLess(len(optimized.sheets), len(baseline.sheets))
        self.assertEqual(optimized.layout_diagnostics, ())
        lower = estimate_sheet_lower_bound(
            self.parts, sheet_width_mm=20, sheet_height_mm=20,
            edge_margin_mm=0,
        )
        self.assertGreaterEqual(len(optimized.sheets), lower)

    def test_optimizer_runs_seed_informed_global_repack_when_lower_bound_not_reached(self):
        # Three 60x20 bars have only 36% of a 100x50 sheet's area, so the
        # area lower bound is one sheet; geometry forces at least two sheets.
        # This guarantees the optimizer cannot early-stop before consolidation.
        parts = [make_part(60, 20, f"BAR-{index}") for index in range(3)]
        snapshots = []
        optimized = nest_parts_optimized(
            parts,
            sheet_width_mm=100,
            sheet_height_mm=50,
            edge_margin_mm=0,
            spacing_mm=0,
            rotation_step_degrees=90,
            max_candidates_per_part=5000,
            placement_snapshot_callback=lambda index, count, strategy, sheets, evaluations:
                snapshots.append(strategy),
        )
        self.assertTrue(optimized.complete, optimized.unplaced_parts)
        self.assertGreater(len(optimized.sheets), estimate_sheet_lower_bound(
            parts, sheet_width_mm=100, sheet_height_mm=50, edge_margin_mm=0,
        ))
        self.assertIn("sparse_sheet_first_global_repack", snapshots)

    def test_optimizer_is_deterministic_for_identical_inputs_and_settings(self):
        first = nest_parts_optimized(self.parts, **self.settings)
        second = nest_parts_optimized(self.parts, **self.settings)
        first_layout = tuple(
            tuple(
                (item.source_part.outer.source_handle, item.rotation_degrees,
                 item.offset_x_mm, item.offset_y_mm)
                for item in sheet.placements
            )
            for sheet in first.sheets
        )
        second_layout = tuple(
            tuple(
                (item.source_part.outer.source_handle, item.rotation_degrees,
                 item.offset_x_mm, item.offset_y_mm)
                for item in sheet.placements
            )
            for sheet in second.sheets
        )
        self.assertEqual(first_layout, second_layout)
        self.assertEqual(first.unplaced_parts, second.unplaced_parts)

    def test_all_twelve_parts_are_accounted_for_exactly_once(self):
        optimized = nest_parts_optimized(self.parts, **self.settings)
        placed = [
            item.source_part.outer.source_handle
            for sheet in optimized.sheets for item in sheet.placements
        ]
        unplaced = [
            self.parts[item.part_index].outer.source_handle
            for item in optimized.unplaced_parts
        ]
        expected = [item.outer.source_handle for item in self.parts]
        self.assertEqual(sorted(placed + unplaced), sorted(expected))
        self.assertEqual(len(placed + unplaced), 12)
        self.assertEqual(len(set(placed + unplaced)), 12)


    def test_optimizer_preserves_spacing_with_adversarial_scattered_parts(self):
        settings = {**self.settings, "spacing_mm": 0.5}
        optimized = nest_parts_optimized(self.parts, **settings)
        self.assertTrue(optimized.complete, optimized.unplaced_parts)
        self.assertEqual(optimized.layout_diagnostics, ())
        placed_handles = [
            item.source_part.outer.source_handle
            for sheet in optimized.sheets for item in sheet.placements
        ]
        self.assertEqual(len(placed_handles), 12)
        self.assertEqual(len(set(placed_handles)), 12)

    def test_optimizer_repack_keeps_every_source_part_and_validates_snapshots(self):
        # Ensure repacking does not lose or duplicate source identities while
        # it rebuilds the complete layout, and every published snapshot remains valid.
        snapshots = []
        optimized = nest_parts_optimized(
            self.parts,
            placement_snapshot_callback=lambda index, count, strategy, sheets, evaluations:
                snapshots.append((strategy, sheets)),
            **self.settings,
        )
        self.assertTrue(optimized.complete)
        handles = [
            item.source_part.outer.source_handle
            for sheet in optimized.sheets for item in sheet.placements
        ]
        self.assertCountEqual(handles, [part.outer.source_handle for part in self.parts])
        self.assertEqual(len(handles), len(set(handles)))
        for _strategy, sheets in snapshots:
            for sheet in sheets:
                for index, placement in enumerate(sheet):
                    peers = tuple(item for peer_index, item in enumerate(sheet) if peer_index != index)
                    from lasercalc_engine.nesting.placement_geometry import validate_placement_candidate
                    from lasercalc_engine.nesting.placement_config import build_sheet_usable_bounds
                    check = validate_placement_candidate(
                        placement,
                        sheet_bounds=build_sheet_usable_bounds(20, 20, 0),
                        spacing_mm=0,
                        placed_parts=peers,
                    )
                    self.assertTrue(check.valid, check.diagnostics)


    def test_optimizer_never_places_a_part_inside_an_internal_void(self):
        owner = make_part(40, 40, "OWNER", hole=(10, 10, 30, 30))
        small = make_part(5, 5, "SMALL")
        optimized = nest_parts_optimized(
            [owner, small],
            sheet_width_mm=40,
            sheet_height_mm=40,
            edge_margin_mm=0,
            spacing_mm=0,
            rotation_step_degrees=90,
            max_candidates_per_part=5000,
        )
        self.assertTrue(optimized.complete, optimized.unplaced_parts)
        self.assertEqual(len(optimized.sheets), 2)
        self.assertEqual(
            {item.source_part.outer.source_handle
             for sheet in optimized.sheets for item in sheet.placements},
            {"OWNER", "SMALL"},
        )


    def test_optimizer_handles_concave_and_mixed_aspect_parts(self):
        parts = [
            make_polygon_part(
                ((0, 0), (40, 0), (40, 10), (10, 10), (10, 40), (0, 40)),
                "CONCAVE-L",
            ),
            make_polygon_part(
                ((0, 0), (30, 0), (15, 8)),
                "TRIANGLE",
            ),
            make_part(8, 32, "TALL-THIN"),
            make_part(26, 9, "WIDE-THIN"),
            make_part(14, 14, "SQUARE"),
        ]
        result = nest_parts_optimized(
            parts,
            sheet_width_mm=100,
            sheet_height_mm=60,
            edge_margin_mm=1,
            spacing_mm=0.5,
            rotation_step_degrees=90,
            max_candidates_per_part=10000,
        )
        self.assertTrue(result.complete, result.unplaced_parts)
        self.assertEqual(result.layout_diagnostics, ())
        handles = [
            item.source_part.outer.source_handle
            for sheet in result.sheets for item in sheet.placements
        ]
        self.assertCountEqual(handles, [part.outer.source_handle for part in parts])
        self.assertEqual(len(handles), len(set(handles)))


    def test_optimizer_repackages_even_after_reaching_area_sheet_lower_bound(self):
        parts = [
            make_part(10, 10, "LOWER-BOUND-A"),
            make_part(10, 10, "LOWER-BOUND-B"),
        ]
        snapshots = []
        result = nest_parts_optimized(
            parts,
            sheet_width_mm=20,
            sheet_height_mm=10,
            edge_margin_mm=0,
            spacing_mm=0,
            rotation_step_degrees=90,
            max_candidates_per_part=5000,
            placement_snapshot_callback=lambda index, count, strategy, sheets, evaluations:
                snapshots.append(strategy),
        )
        self.assertTrue(result.complete, result.unplaced_parts)
        self.assertEqual(len(result.sheets), 1)
        self.assertEqual(
            estimate_sheet_lower_bound(
                parts, sheet_width_mm=20, sheet_height_mm=10, edge_margin_mm=0,
            ),
            1,
        )
        self.assertIn("sparse_sheet_first_global_repack", snapshots)

    def test_objective_prefers_compact_layouts_with_same_sheet_count(self):
        first = make_part(10, 10, "COMPACT-A")
        second = make_part(10, 10, "COMPACT-B")
        bounds = build_sheet_usable_bounds(100, 100, 0)
        compact = (
            transform_part_geometry(first, rotation_degrees=0, offset_x_mm=0, offset_y_mm=0),
            transform_part_geometry(second, rotation_degrees=0, offset_x_mm=10, offset_y_mm=0),
        )
        fragmented = (
            transform_part_geometry(first, rotation_degrees=0, offset_x_mm=0, offset_y_mm=0),
            transform_part_geometry(second, rotation_degrees=0, offset_x_mm=80, offset_y_mm=0),
        )
        compact_result = NestingResult(
            sheets=(SheetLayout(0, bounds, compact, 10000, 200, 9800),),
            unplaced_parts=(),
            candidate_evaluations=100,
        )
        fragmented_result = NestingResult(
            sheets=(SheetLayout(0, bounds, fragmented, 10000, 200, 9800),),
            unplaced_parts=(),
            candidate_evaluations=10,
        )
        self.assertLess(_objective(compact_result), _objective(fragmented_result))


if __name__ == "__main__":
    unittest.main()
