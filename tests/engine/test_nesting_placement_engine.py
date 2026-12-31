"""Tests for deterministic bounded single- and multi-sheet nesting."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting import (
    NestingCancelledError,
    nest_parts_multi_sheet,\n    nest_parts_optimized,
)
from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.topology import ValidatedContour


def rectangle(width, height, handle):
    points = (
        Point2D(0, 0), Point2D(width, 0), Point2D(width, height),
        Point2D(0, height), Point2D(0, 0),
    )
    return ValidatedContour(
        points=points,
        area_mm2=width * height,
        bounds_mm=(0.0, 0.0, float(width), float(height)),
        source_entity_type="LWPOLYLINE",
        source_handle=handle,
    )


def part(width, height, handle):
    return PartGeometry(outer=rectangle(width, height, handle), internal_voids=())


class NestingPlacementEngineTests(unittest.TestCase):
    def run_nesting(self, parts, **overrides):
        settings = {
            "sheet_width_mm": 40,
            "sheet_height_mm": 40,
            "edge_margin_mm": 2,
            "spacing_mm": 1,
            "rotation_step_degrees": 90,
        }
        settings.update(overrides)
        return nest_parts_multi_sheet(parts, **settings)

    def test_two_parts_fit_on_one_sheet_with_configured_spacing(self):
        result = self.run_nesting([part(15, 15, "A"), part(15, 15, "B")])
        self.assertTrue(result.complete)
        self.assertEqual(len(result.sheets), 1)
        self.assertEqual(len(result.sheets[0].placements), 2)
        self.assertEqual(result.layout_diagnostics, ())
        first, second = result.sheets[0].placements
        self.assertGreaterEqual(
            min(
                abs(first.bounds_mm[2] - second.bounds_mm[0]),
                abs(second.bounds_mm[2] - first.bounds_mm[0]),
                abs(first.bounds_mm[3] - second.bounds_mm[1]),
                abs(second.bounds_mm[3] - first.bounds_mm[1]),
            ),
            1.0,
        )

    def test_additional_sheets_are_allocated_when_needed(self):
        result = self.run_nesting(
            [part(20, 20, "A"), part(20, 20, "B"), part(20, 20, "C")],
            sheet_width_mm=30,
            sheet_height_mm=30,
        )
        self.assertTrue(result.complete)
        self.assertEqual(len(result.sheets), 3)
        self.assertEqual([len(sheet.placements) for sheet in result.sheets], [1, 1, 1])
        self.assertEqual(result.layout_diagnostics, ())

    def test_part_too_large_is_reported_without_empty_sheet(self):
        result = self.run_nesting(
            [part(50, 50, "TOO-LARGE")],
            sheet_width_mm=30,
            sheet_height_mm=30,
        )
        self.assertFalse(result.complete)
        self.assertEqual(result.sheets, ())
        self.assertEqual(result.unplaced_parts[0].code, "part_does_not_fit")

    def test_candidate_budget_is_enforced_and_reported(self):
        result = self.run_nesting(
            [part(10, 10, "A")],
            max_candidates_per_part=1,
        )
        self.assertTrue(result.complete)
        self.assertLessEqual(result.candidate_evaluations, 1)

    def test_same_input_produces_identical_layout(self):
        parts = [part(12, 10, "A"), part(8, 15, "B"), part(10, 10, "C")]
        first = self.run_nesting(parts)
        second = self.run_nesting(parts)
        self.assertEqual(first, second)
        self.assertEqual(first.layout_diagnostics, ())

    def test_multi_start_optimizer_is_deterministic_and_preserves_source_parts(self):\n        parts = [part(12, 10, "A"), part(8, 15, "B"), part(10, 10, "C")]\n        first = nest_parts_optimized(\n            parts, sheet_width_mm=40, sheet_height_mm=40, edge_margin_mm=1,\n            spacing_mm=0.1, rotation_step_degrees=90,\n        )\n        second = nest_parts_optimized(\n            parts, sheet_width_mm=40, sheet_height_mm=40, edge_margin_mm=1,\n            spacing_mm=0.1, rotation_step_degrees=90,\n        )\n        self.assertEqual(first, second)\n        self.assertTrue(first.complete)\n        handles = {placed.source_part.outer.source_handle for sheet in first.sheets for placed in sheet.placements}\n        self.assertEqual(handles, {"A", "B", "C"})\n\n    def test_progress_callback_reports_part_counts(self):
        progress = []
        result = nest_parts_multi_sheet(
            [part(10, 10, "A"), part(10, 10, "B")],
            sheet_width_mm=40,
            sheet_height_mm=40,
            edge_margin_mm=1,
            spacing_mm=0.1,
            rotation_step_degrees=90,
            progress_callback=lambda index, total: progress.append((index, total)),
        )
        self.assertTrue(result.complete)
        self.assertEqual(progress, [(0, 2), (1, 2)])

    def test_cancellation_is_checked_before_and_during_candidate_search(self):
        checks = []
        def cancel_after_first_check():
            checks.append(True)
            return len(checks) > 1

        with self.assertRaises(NestingCancelledError):
            nest_parts_multi_sheet(
                [part(10, 10, "A")],
                sheet_width_mm=40,
                sheet_height_mm=40,
                edge_margin_mm=1,
                spacing_mm=0.1,
                rotation_step_degrees=90,
                cancel_check=cancel_after_first_check,
            )
        self.assertGreaterEqual(len(checks), 2)

    def test_invalid_part_inputs_and_candidate_budget_are_rejected(self):
        with self.assertRaises(ValueError):
            self.run_nesting([object()])
        with self.assertRaises(ValueError):
            self.run_nesting([part(10, 10, "A")], max_candidates_per_part=0)


if __name__ == "__main__":
    unittest.main()
