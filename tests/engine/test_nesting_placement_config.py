"""Tests for the deterministic Phase 2 placement settings primitives."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting import (
    PlacementSettingsError,
    build_sheet_usable_bounds,
    generate_rotation_angles,
    validate_part_spacing_mm,
)


class NestingPlacementConfigTests(unittest.TestCase):
    def test_rotation_step_generates_deterministic_unique_angles(self):
        self.assertEqual(generate_rotation_angles(90), (0.0, 90.0, 180.0, 270.0))
        self.assertEqual(generate_rotation_angles(360), (0.0,))
        angles = generate_rotation_angles(7)
        self.assertEqual(angles[0], 0.0)
        self.assertEqual(angles[-1], 357.0)
        self.assertEqual(len(angles), len(set(angles)))
        self.assertTrue(all(0.0 <= angle < 360.0 for angle in angles))

    def test_invalid_or_unbounded_rotation_steps_are_rejected(self):
        for step in (0, -1, 360.1, float("nan"), float("inf"), True, "15"):
            with self.subTest(step=step):
                with self.assertRaises(PlacementSettingsError):
                    generate_rotation_angles(step)
        with self.assertRaisesRegex(PlacementSettingsError, "more than"):
            generate_rotation_angles(0.01)

    def test_part_spacing_accepts_zero_and_configured_fractional_millimeters(self):
        self.assertEqual(validate_part_spacing_mm(0), 0.0)
        self.assertEqual(validate_part_spacing_mm(0.1), 0.1)
        self.assertEqual(validate_part_spacing_mm(1), 1.0)
        for spacing in (-0.1, float("nan"), float("inf"), True, "0.1"):
            with self.subTest(spacing=spacing):
                with self.assertRaises(PlacementSettingsError):
                    validate_part_spacing_mm(spacing)

    def test_sheet_bounds_apply_symmetric_edge_margin(self):
        bounds = build_sheet_usable_bounds(600, 900, 5)
        self.assertEqual(
            (bounds.min_x_mm, bounds.min_y_mm, bounds.max_x_mm, bounds.max_y_mm),
            (5.0, 5.0, 595.0, 895.0),
        )
        self.assertEqual((bounds.width_mm, bounds.height_mm), (590.0, 890.0))

    def test_invalid_sheet_dimensions_and_margin_are_rejected(self):
        for values in (
            (0, 900, 1),
            (600, -1, 1),
            (600, 900, -1),
            (600, 900, 300),
            (600, 900, 450),
            (float("nan"), 900, 1),
            (600, float("inf"), 1),
            (600, 900, True),
        ):
            with self.subTest(values=values):
                with self.assertRaises(PlacementSettingsError):
                    build_sheet_usable_bounds(*values)


if __name__ == "__main__":
    unittest.main()
