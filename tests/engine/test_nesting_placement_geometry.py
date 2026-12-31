"""Regression tests for conservative placement transforms and collision rules."""
from __future__ import annotations

import sys
from dataclasses import replace
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting import (
    PlacementGeometryError,
    build_sheet_usable_bounds,
    transform_part_geometry,
    validate_placement_candidate,
)
from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.topology import ValidatedContour


def contour(coords, handle):
    points = tuple(Point2D(x, y) for x, y in coords)
    xs, ys = [p.x_mm for p in points[:-1]], [p.y_mm for p in points[:-1]]
    area = abs(sum(
        points[i].x_mm * points[i + 1].y_mm - points[i + 1].x_mm * points[i].y_mm
        for i in range(len(points) - 1)
    )) / 2
    return ValidatedContour(
        points=points,
        area_mm2=area,
        bounds_mm=(min(xs), min(ys), max(xs), max(ys)),
        source_entity_type="LWPOLYLINE",
        source_handle=handle,
    )


def square_part(x1, y1, x2, y2, *, hole=None, handle="OUTER"):
    outer = contour(
        [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)],
        handle,
    )
    voids = ()
    if hole:
        hx1, hy1, hx2, hy2 = hole
        voids = (contour(
            [(hx1, hy1), (hx2, hy1), (hx2, hy2), (hx1, hy2), (hx1, hy1)],
            "VOID",
        ),)
    return PartGeometry(outer=outer, internal_voids=voids)


class NestingPlacementGeometryTests(unittest.TestCase):
    def setUp(self):
        self.sheet = build_sheet_usable_bounds(100, 100, 2)

    def test_transform_rotates_and_translates_all_contours(self):
        part = square_part(0, 0, 10, 20, hole=(2, 2, 4, 4))
        placed = transform_part_geometry(
            part, rotation_degrees=90, offset_x_mm=30, offset_y_mm=40
        )
        self.assertEqual(placed.bounds_mm, (10.0, 40.0, 30.0, 50.0))
        self.assertEqual(len(placed.internal_voids), 1)
        self.assertEqual(placed.outer_points[0], Point2D(30.0, 40.0))

    def test_candidate_inside_another_parts_hole_is_rejected(self):
        owner = transform_part_geometry(
            square_part(10, 10, 50, 50, hole=(20, 20, 40, 40)),
            rotation_degrees=0, offset_x_mm=0, offset_y_mm=0,
        )
        nested = transform_part_geometry(
            square_part(25, 25, 30, 30, handle="NESTED"),
            rotation_degrees=0, offset_x_mm=0, offset_y_mm=0,
        )
        result = validate_placement_candidate(
            nested, sheet_bounds=self.sheet, spacing_mm=0, placed_parts=(owner,)
        )
        self.assertFalse(result.valid)
        self.assertIn("part_overlap", {item.code for item in result.diagnostics})

    def test_spacing_is_enforced_between_distinct_parts(self):
        first = transform_part_geometry(
            square_part(5, 5, 15, 15), rotation_degrees=0,
            offset_x_mm=0, offset_y_mm=0,
        )
        second = transform_part_geometry(
            square_part(16, 5, 26, 15), rotation_degrees=0,
            offset_x_mm=0, offset_y_mm=0,
        )
        result = validate_placement_candidate(
            second, sheet_bounds=self.sheet, spacing_mm=2, placed_parts=(first,)
        )
        self.assertFalse(result.valid)
        self.assertIn("insufficient_part_spacing", {item.code for item in result.diagnostics})

    def test_non_overlapping_parts_with_enough_spacing_are_valid(self):
        first = transform_part_geometry(
            square_part(5, 5, 15, 15), rotation_degrees=0,
            offset_x_mm=0, offset_y_mm=0,
        )
        second = transform_part_geometry(
            square_part(17, 5, 27, 15), rotation_degrees=0,
            offset_x_mm=0, offset_y_mm=0,
        )
        result = validate_placement_candidate(
            second, sheet_bounds=self.sheet, spacing_mm=2, placed_parts=(first,)
        )
        self.assertTrue(result.valid)
        self.assertEqual(result.diagnostics, ())

    def test_sheet_margin_is_enforced_after_rotation_and_translation(self):
        part = transform_part_geometry(
            square_part(0, 0, 10, 10), rotation_degrees=45,
            offset_x_mm=-1, offset_y_mm=10,
        )
        result = validate_placement_candidate(
            part, sheet_bounds=self.sheet, spacing_mm=0
        )
        self.assertFalse(result.valid)
        self.assertIn("outside_sheet_bounds", {item.code for item in result.diagnostics})

    def test_exact_edge_contact_is_allowed_when_spacing_is_zero(self):
        first = transform_part_geometry(
            square_part(5, 5, 15, 15), rotation_degrees=0,
            offset_x_mm=0, offset_y_mm=0,
        )
        touching = transform_part_geometry(
            square_part(15, 5, 25, 15), rotation_degrees=0,
            offset_x_mm=0, offset_y_mm=0,
        )
        result = validate_placement_candidate(
            touching, sheet_bounds=self.sheet, spacing_mm=0, placed_parts=(first,)
        )
        self.assertTrue(result.valid)

    def test_validator_recomputes_bounds_instead_of_trusting_metadata(self):
        candidate = transform_part_geometry(
            square_part(0, 0, 10, 10), rotation_degrees=0,
            offset_x_mm=0, offset_y_mm=0,
        )
        forged = replace(candidate, bounds_mm=(2.0, 2.0, 12.0, 12.0))
        result = validate_placement_candidate(
            forged, sheet_bounds=self.sheet, spacing_mm=0
        )
        self.assertFalse(result.valid)
        self.assertIn("outside_sheet_bounds", {item.code for item in result.diagnostics})

    def test_invalid_rotation_is_rejected(self):
        with self.assertRaises(PlacementGeometryError):
            transform_part_geometry(
                square_part(0, 0, 10, 10), rotation_degrees=360,
                offset_x_mm=0, offset_y_mm=0,
            )


if __name__ == "__main__":
    unittest.main()
