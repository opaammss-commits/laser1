"""Tests for deterministic bounded single- and multi-sheet nesting."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting import (
    NestingCancelledError,
    nest_parts_multi_sheet,
    nest_parts_optimized,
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

    def test_multi_start_optimizer_is_deterministic_and_preserves_source_parts(self):
        parts = [part(12, 10, "A"), part(8, 15, "B"), part(10, 10, "C")]
        first = nest_parts_optimized(
            parts, sheet_width_mm=40, sheet_height_mm=40, edge_margin_mm=1,
            spacing_mm=0.1, rotation_step_degrees=90,
        )
        second = nest_parts_optimized(
            parts, sheet_width_mm=40, sheet_height_mm=40, edge_margin_mm=1,
            spacing_mm=0.1, rotation_step_degrees=90,
        )
        self.assertEqual(first, second)
        self.assertTrue(first.complete)
        handles = {placed.source_part.outer.source_handle for sheet in first.sheets for placed in sheet.placements}
        self.assertEqual(handles, {"A", "B", "C"})

    def test_optimizer_is_never_worse_than_its_source_order_baseline(self):
        parts = [
            part(19, 7, "A"), part(8, 17, "B"), part(11, 9, "C"),
            part(7, 13, "D"), part(10, 10, "E"),
        ]
        settings = {
            "sheet_width_mm": 30, "sheet_height_mm": 30,
            "edge_margin_mm": 1, "spacing_mm": 0.1,
            "rotation_step_degrees": 90, "max_candidates_per_part": 5000,
        }
        baseline = nest_parts_multi_sheet(parts, **settings)
        optimized = nest_parts_optimized(parts, **settings)
        self.assertLessEqual(len(optimized.unplaced_parts), len(baseline.unplaced_parts))
        self.assertLessEqual(len(optimized.sheets), len(baseline.sheets))

    def test_adversarial_benchmark_multi_start_reduces_sheet_count(self):
        # Source order places the three smaller shapes before the 11x12 piece.
        # A largest-area start places the 11x12 first and fits all four on one sheet.
        parts = [
            part(11, 9, "A"), part(12, 8, "B"),
            part(3, 9, "C"), part(11, 12, "D"),
        ]
        settings = {
            "sheet_width_mm": 20, "sheet_height_mm": 20,
            "edge_margin_mm": 0, "spacing_mm": 0,
            "rotation_step_degrees": 90, "max_candidates_per_part": 5000,
        }
        baseline = nest_parts_multi_sheet(parts, **settings)
        optimized = nest_parts_optimized(parts, **settings)
        self.assertEqual(len(baseline.sheets), 2)
        self.assertEqual(len(optimized.sheets), 1)
        self.assertTrue(optimized.complete)
        self.assertEqual(optimized.layout_diagnostics, ())
    def test_optimizer_reports_total_work_within_aggregate_budget(self):
        result = nest_parts_optimized(
            [part(10, 10, "A"), part(8, 12, "B")],
            sheet_width_mm=40, sheet_height_mm=40, edge_margin_mm=1,
            spacing_mm=0.1, rotation_step_degrees=90,
            max_optimization_strategies=5,
            max_total_candidate_evaluations=20,
            max_candidates_per_part=100,
        )
        self.assertLessEqual(result.candidate_evaluations, 20)

    def test_optimizer_rejects_an_aggregate_budget_below_minimum(self):
        with self.assertRaises(ValueError):
            nest_parts_optimized(
                [part(10, 10, "A"), part(8, 12, "B")],
                sheet_width_mm=40, sheet_height_mm=40, edge_margin_mm=1,
                spacing_mm=0.1, rotation_step_degrees=90,
                max_total_candidate_evaluations=1,
            )

    def test_progress_callback_reports_part_counts(self):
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

    def test_live_snapshot_callback_emits_only_real_placed_geometry(self):
        snapshots = []
        result = nest_parts_multi_sheet(
            [part(10, 10, "A"), part(8, 12, "B")],
            sheet_width_mm=40,
            sheet_height_mm=40,
            edge_margin_mm=1,
            spacing_mm=0.1,
            rotation_step_degrees=90,
            placement_snapshot_callback=lambda index, total, sheets: snapshots.append((index, total, sheets)),
        )
        self.assertTrue(result.complete)
        self.assertEqual([item[0] for item in snapshots], [1, 2])
        self.assertTrue(all(item[1] == 2 for item in snapshots))
        self.assertEqual([sum(len(sheet) for sheet in item[2]) for item in snapshots], [1, 2])
        self.assertIsInstance(snapshots[-1][2], tuple)
        self.assertIsInstance(snapshots[-1][2][0], tuple)

    def test_optimizer_forwards_live_snapshots_with_strategy_name(self):
        snapshots = []
        result = nest_parts_optimized(
            [part(10, 10, "A"), part(8, 12, "B")],
            sheet_width_mm=40,
            sheet_height_mm=40,
            edge_margin_mm=1,
            spacing_mm=0.1,
            rotation_step_degrees=90,
            max_optimization_strategies=3,
            placement_snapshot_callback=lambda index, total, strategy, sheets: snapshots.append(
                (index, total, strategy, sheets)
            ),
        )
        self.assertTrue(result.complete)
        self.assertTrue(snapshots)
        self.assertTrue(all(item[2] for item in snapshots))
        self.assertTrue(all(isinstance(item[3], tuple) for item in snapshots))

    def test_budget_exhaustion_on_occupied_sheet_still_checks_fresh_sheet(self):
        result = nest_parts_multi_sheet(
            [part(30, 30, "A"), part(30, 30, "B")],
            sheet_width_mm=40,
            sheet_height_mm=40,
            edge_margin_mm=1,
            spacing_mm=0,
            rotation_step_degrees=90,
            max_candidates_per_part=1,
        )
        self.assertTrue(result.complete)
        self.assertEqual(len(result.sheets), 2)
        self.assertEqual(sum(len(sheet.placements) for sheet in result.sheets), 2)

    def test_optimizer_stops_on_exact_operator_approved_strategy(self):
        approved = {"strategy": None}
        progress = []

        def snapshot(index, total, strategy, sheets):
            if index == total and sum(len(sheet) for sheet in sheets) == total:
                approved["strategy"] = strategy

        result = nest_parts_optimized(
            [part(10, 10, "A"), part(8, 12, "B")],
            sheet_width_mm=40,
            sheet_height_mm=40,
            edge_margin_mm=1,
            spacing_mm=0.1,
            rotation_step_degrees=90,
            max_optimization_strategies=5,
            progress_callback=lambda index, total: progress.append((index, total)),
            placement_snapshot_callback=snapshot,
            accept_check=lambda: approved["strategy"],
            accept_finalize=lambda: approved["strategy"],
        )
        self.assertTrue(result.complete)
        self.assertIsNotNone(approved["strategy"])
        self.assertEqual(len(progress), 2)
        self.assertEqual(
            {placed.source_part.outer.source_handle for sheet in result.sheets for placed in sheet.placements},
            {"A", "B"},
        )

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
