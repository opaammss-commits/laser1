"""Tests for DXF vector path-length measurement."""
from __future__ import annotations

import math
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.dxf.metadata import DxfImportError  # noqa: E402
from lasercalc_engine.dxf.entities import inspect_modelspace_entities  # noqa: E402
from lasercalc_engine.dxf.measure import (  # noqa: E402
    _flatten_spline_points,
    _expand_insert,
    _require_finite,
    MAX_SPLINE_FLATTENED_POINTS,
    measure_modelspace_paths,
)


class DxfPathMeasurementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import ezdxf  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("ezdxf geometry extra is not installed")

    def test_large_minsert_expansion_stops_at_configured_entity_limit(self) -> None:
        import ezdxf
        from lasercalc_engine.dxf.metadata import DxfImportError

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "large-array.dxf"
            doc = ezdxf.new("R2013")
            block = doc.blocks.new("SMALL_PART")
            block.add_line((0, 0), (1, 0))
            insert = doc.modelspace().add_blockref("SMALL_PART", (0, 0))
            insert.dxf.row_count = 100
            insert.dxf.column_count = 100
            insert.dxf.row_spacing = 2
            insert.dxf.column_spacing = 2
            doc.saveas(path)

            with self.assertRaisesRegex(DxfImportError, "Expanded DXF exceeds"):
                measure_modelspace_paths(path, max_entities=3)

    def test_empty_minsert_array_is_bounded_even_without_leaf_entities(self) -> None:
        import ezdxf
        from lasercalc_engine.dxf.metadata import DxfImportError

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty-large-array.dxf"
            doc = ezdxf.new("R2013")
            empty_block = doc.blocks.new("EMPTY_PART")
            insert = doc.modelspace().add_blockref("EMPTY_PART", (0, 0))
            insert.dxf.row_count = 10
            insert.dxf.column_count = 10
            insert.dxf.row_spacing = 2
            insert.dxf.column_spacing = 2
            doc.saveas(path)

            with self.assertRaisesRegex(DxfImportError, "block instances"):
                measure_modelspace_paths(path, max_entities=3)

    def test_source_modelspace_scan_obeys_entity_limit(self) -> None:
        import ezdxf
        from lasercalc_engine.dxf.metadata import DxfImportError

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source-limit.dxf"
            doc = ezdxf.new()
            msp = doc.modelspace()
            msp.add_line((0, 0), (1, 0))
            msp.add_line((0, 1), (1, 1))
            doc.saveas(path)

            with self.assertRaisesRegex(DxfImportError, "Modelspace entity limit"):
                measure_modelspace_paths(path, max_entities=1)

    def test_expansion_safety_limits_reject_unbounded_configuration(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "limits.dxf"
            doc = ezdxf.new()
            doc.modelspace().add_line((0, 0), (1, 0))
            doc.saveas(path)

            for options in (
                {"max_entities": 1_000_001},
                {"max_entities": True},
                {"max_block_depth": 33},
                {"max_block_depth": 1.5},
            ):
                with self.subTest(options=options):
                    with self.assertRaises(ValueError):
                        measure_modelspace_paths(path, **options)

    def test_block_expansion_does_not_swallow_fatal_errors(self) -> None:
        import ezdxf

        doc = ezdxf.new("R2013")
        block = doc.blocks.new("BROKEN")
        block.add_line((0, 0), (1, 0))
        insert = doc.modelspace().add_blockref("BROKEN", (0, 0))

        for error in (MemoryError("out of memory"), DxfImportError("resource cap")):
            with self.subTest(error=type(error).__name__):
                with patch("ezdxf.transform.copies", side_effect=error):
                    with self.assertRaises(type(error)):
                        list(_expand_insert(
                            insert,
                            source_index=0,
                            source_handle=None,
                            inherited_layer="0",
                            block_stack=(),
                            instance_path=(),
                            depth=0,
                            max_block_depth=8,
                            warnings=set(),
                        ))

    def test_block_expansion_reports_recoverable_transform_errors(self) -> None:
        import ezdxf

        doc = ezdxf.new("R2013")
        block = doc.blocks.new("DAMAGED")
        block.add_line((0, 0), (1, 0))
        insert = doc.modelspace().add_blockref("DAMAGED", (0, 0))
        warnings = set()

        with patch(
            "ezdxf.transform.copies",
            side_effect=RuntimeError("damaged block entity"),
        ):
            leaves = list(_expand_insert(
                insert,
                source_index=0,
                source_handle=None,
                inherited_layer="0",
                block_stack=(),
                instance_path=(),
                depth=0,
                max_block_depth=8,
                warnings=warnings,
            ))

        self.assertEqual(leaves, [])
        self.assertTrue(any("damaged block entity" in item for item in warnings))

    def test_block_instance_enumeration_preserves_resource_errors(self) -> None:
        insert = SimpleNamespace(
            dxf=SimpleNamespace(name="BROKEN"),
            multi_insert=lambda: (_ for _ in ()).throw(MemoryError("out of memory")),
        )
        with self.assertRaises(MemoryError):
            list(_expand_insert(
                insert,
                source_index=0,
                source_handle=None,
                inherited_layer="0",
                block_stack=(),
                instance_path=(),
                depth=0,
                max_block_depth=8,
                warnings=set(),
            ))

    def test_spline_flattening_stops_at_hard_point_limit(self) -> None:
        class OversizedSpline:
            def flattening(self, *, distance):
                for index in range(MAX_SPLINE_FLATTENED_POINTS + 1):
                    yield index

        with self.assertRaisesRegex(ValueError, "SPLINE flattening exceeds"):
            _flatten_spline_points(OversizedSpline(), 0.01)

    def test_spline_tolerance_must_be_finite(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tolerance.dxf"
            doc = ezdxf.new()
            doc.modelspace().add_line((0, 0), (1, 0))
            doc.saveas(path)
            for value in (float("nan"), float("inf"), float("-inf"), True, "0.01", None, 0, -1):
                with self.subTest(tolerance=value):
                    with self.assertRaises(ValueError):
                        measure_modelspace_paths(path, spline_tolerance=value)

    def test_non_finite_geometry_values_are_rejected(self) -> None:
        for values in ((float("nan"),), (float("inf"),), (1.0, float("-inf"))):
            with self.subTest(values=values):
                with self.assertRaisesRegex(ValueError, "non-finite"):
                    _require_finite(values, "fixture geometry")

    def test_non_finite_unit_conversion_is_excluded_from_totals(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "conversion-overflow.dxf"
            doc = ezdxf.new("R2013")
            doc.modelspace().add_line((0, 0), (1, 0))
            doc.saveas(path)

            with patch(
                "lasercalc_engine.dxf.measure._measure_entity",
                return_value=(1e307, "exact", None, None),
            ):
                report = measure_modelspace_paths(path, unit_override_code=1)

        self.assertEqual(report.measured_path_count, 0)
        self.assertEqual(report.total_length_drawing_units, 0.0)
        self.assertEqual(report.total_length_mm, 0.0)
        self.assertIsNone(report.measurements[0].length_drawing_units)
        self.assertTrue(any("converted millimeter length is non-finite" in item
                            for item in report.warnings))

    def test_accumulated_path_total_overflow_skips_only_overflowing_path(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "total-overflow.dxf"
            doc = ezdxf.new("R2013")
            msp = doc.modelspace()
            msp.add_line((0, 0), (1, 0), dxfattribs={"layer": "CUT"})
            msp.add_line((0, 1), (1, 1), dxfattribs={"layer": "CUT"})
            doc.saveas(path)

            with patch(
                "lasercalc_engine.dxf.measure._measure_entity",
                side_effect=[
                    (1e308, "exact", None, None),
                    (1e308, "exact", None, None),
                ],
            ):
                report = measure_modelspace_paths(path, unit_override_code=4)

        self.assertEqual(report.measured_path_count, 1)
        self.assertEqual(report.total_length_drawing_units, 1e308)
        self.assertEqual(report.by_layer[0].path_count, 1)
        self.assertIsNone(report.measurements[1].length_drawing_units)
        self.assertTrue(any("accumulated path total" in item
                            for item in report.warnings))

    def test_exact_line_circle_arc_and_bulge_polyline_lengths(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lengths.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            msp = doc.modelspace()
            msp.add_line((0, 0), (3, 4), dxfattribs={"layer": "CUT"})
            msp.add_circle((20, 20), 2, dxfattribs={"layer": "CUT"})
            msp.add_arc((30, 30), 2, 0, 90, dxfattribs={"layer": "CUT"})
            msp.add_lwpolyline(
                [(0, 0, 1.0), (10, 0, 0.0)],
                format="xyb",
                dxfattribs={"layer": "CUT"},
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            expected = 5.0 + (2.0 * math.pi * 2.0) + math.pi + (5.0 * math.pi)
            self.assertEqual(report.entity_count, 4)
            self.assertEqual(report.measured_path_count, 4)
            self.assertAlmostEqual(report.total_length_drawing_units, expected, places=9)
            self.assertAlmostEqual(report.total_length_mm or 0.0, expected, places=9)
            self.assertEqual(report.by_layer[0].layer, "CUT")
            self.assertEqual(report.by_layer[0].path_count, 4)

    def test_unitless_length_is_not_reported_as_mm_until_override(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unitless.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 0
            doc.modelspace().add_line((0, 0), (3, 4))
            doc.saveas(path)

            unresolved = measure_modelspace_paths(path)
            self.assertAlmostEqual(unresolved.total_length_drawing_units, 5.0)
            self.assertIsNone(unresolved.total_length_mm)

            resolved = measure_modelspace_paths(path, unit_override_code=4)
            self.assertAlmostEqual(resolved.total_length_mm or 0.0, 5.0)

    def test_ellipse_length_uses_adaptive_integration(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ellipse.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 4
            doc.modelspace().add_ellipse(
                center=(0, 0),
                major_axis=(2, 0),
                ratio=0.5,
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measurements[0].method, "adaptive_simpson")
            # Ramanujan's approximation for a=2, b=1 is a high-quality reference.
            h = ((2.0 - 1.0) / (2.0 + 1.0)) ** 2
            expected = math.pi * (2.0 + 1.0) * (
                1.0 + (3.0 * h) / (10.0 + math.sqrt(4.0 - 3.0 * h))
            )
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                expected,
                places=5,
            )

    def test_spline_is_approximated_and_block_geometry_is_expanded(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spline-insert.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 4
            msp = doc.modelspace()
            msp.add_spline(fit_points=[(0, 0), (1, 0), (2, 0)], degree=2)
            block = doc.blocks.new("PART")
            block.add_line((0, 0), (10, 0))
            msp.add_blockref("PART", (10, 10))
            doc.saveas(path)

            report = measure_modelspace_paths(path, spline_tolerance=0.001)
            self.assertEqual(report.measurements[0].method, "adaptive_flattening")
            self.assertAlmostEqual(report.measurements[0].length_drawing_units or 0.0, 2.0, places=3)
            self.assertEqual(report.measurements[1].entity_type, "LINE")
            self.assertAlmostEqual(report.measurements[1].length_drawing_units or 0.0, 10.0)
            self.assertEqual(report.measurements[1].instance_path, ("PART[0]",))
            self.assertEqual(report.entity_count, 2)
            self.assertEqual(report.expanded_entity_count, 2)

    def test_uniform_scale_minsert_array_and_layer_zero_inheritance(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "arrays.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.layers.new("CUT", dxfattribs={"color": 1})
            block = doc.blocks.new("PART")
            block.add_line((0, 0), (5, 0), dxfattribs={"layer": "0"})

            scaled = doc.modelspace().add_blockref(
                "PART",
                (10, 20),
                dxfattribs={"layer": "CUT", "xscale": 2.0},
            )
            array = doc.modelspace().add_blockref(
                "PART",
                (0, 0),
                dxfattribs={"layer": "CUT"},
            )
            array.dxf.row_count = 2
            array.dxf.column_count = 3
            array.dxf.row_spacing = 20
            array.dxf.column_spacing = 30
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.entity_count, 2)
            self.assertEqual(report.expanded_entity_count, 7)
            self.assertEqual(report.measured_path_count, 7)
            self.assertAlmostEqual(report.total_length_drawing_units, 40.0)
            self.assertEqual({item.layer for item in report.measurements}, {"CUT"})
            self.assertEqual(
                sum(1 for item in report.measurements if len(item.instance_path) == 1),
                7,
            )

    def test_nested_block_and_nonuniform_circle_transform(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested-blocks.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            inner = doc.blocks.new("INNER")
            inner.add_line((0, 0), (5, 0))
            outer = doc.blocks.new("OUTER")
            outer.add_blockref("INNER", (2, 0))
            doc.modelspace().add_blockref(
                "OUTER",
                (10, 0),
                dxfattribs={"xscale": 2.0, "layer": "CUT"},
            )

            circle_block = doc.blocks.new("CIRCLE_PART")
            circle_block.add_circle((0, 0), 1.0)
            doc.modelspace().add_blockref(
                "CIRCLE_PART",
                (50, 0),
                dxfattribs={"xscale": 2.0, "yscale": 1.0, "layer": "ENGRAVE"},
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.expanded_entity_count, 2)
            line, ellipse = report.measurements
            self.assertEqual(line.instance_path, ("OUTER[0]", "INNER[0]"))
            self.assertAlmostEqual(line.length_drawing_units or 0.0, 10.0)
            self.assertEqual(ellipse.entity_type, "ELLIPSE")
            self.assertEqual(ellipse.method, "adaptive_simpson")
            self.assertAlmostEqual(ellipse.length_drawing_units or 0.0, 9.6884482, places=5)

    def test_nonuniformly_scaled_block_arc_is_measured_as_ellipse(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scaled-block-arc.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            block = doc.blocks.new("ARC_PART")
            block.add_arc((0, 0), 1.0, 0.0, 90.0)
            doc.modelspace().add_blockref(
                "ARC_PART",
                (20, 20),
                dxfattribs={"xscale": 2.0, "yscale": 1.0},
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.expanded_entity_count, 1)
            self.assertEqual(report.measured_path_count, 1)
            self.assertEqual(report.measurements[0].entity_type, "ELLIPSE")
            self.assertEqual(report.measurements[0].method, "adaptive_simpson")
            # Quarter of an ellipse with semi-axes 2 and 1.
            expected = 2.422112055136919
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                expected,
                places=4,
            )

    def test_minsert_rotated_instances_keep_independent_path_lengths(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rotated-minsert.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            block = doc.blocks.new("LINE_PART")
            block.add_line((0, 0), (3, 4))
            insert = doc.modelspace().add_blockref("LINE_PART", (0, 0))
            insert.dxf.row_count = 2
            insert.dxf.column_count = 2
            insert.dxf.row_spacing = 20
            insert.dxf.column_spacing = 30
            insert.dxf.rotation = 37.0
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.entity_count, 1)
            self.assertEqual(report.expanded_entity_count, 4)
            self.assertEqual(report.measured_path_count, 4)
            self.assertAlmostEqual(report.total_length_drawing_units, 20.0)
            self.assertEqual(len({item.instance_path for item in report.measurements}), 4)

    def test_nonuniformly_scaled_rotated_block_spline_is_measured(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "transformed-spline.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            block = doc.blocks.new("SPLINE_PART")
            block.add_spline(
                fit_points=[(0, 0), (1, 2), (3, 2), (4, 0)],
                degree=3,
            )
            insert = doc.modelspace().add_blockref(
                "SPLINE_PART",
                (10, 20),
                dxfattribs={
                    "xscale": 2.0,
                    "yscale": 0.5,
                    "rotation": 25.0,
                },
            )
            doc.saveas(path)

            source_spline = block.query("SPLINE").first
            matrix = next(insert.multi_insert()).matrix44()
            reference_points = [
                matrix.transform(point)
                for point in source_spline.flattening(distance=1e-5)
            ]
            expected = sum(
                math.hypot(b.x - a.x, b.y - a.y)
                for a, b in zip(reference_points, reference_points[1:])
            )

            report = measure_modelspace_paths(path, spline_tolerance=1e-4)
            measurement = report.measurements[0]
            self.assertEqual(measurement.entity_type, "SPLINE")
            self.assertEqual(measurement.method, "adaptive_flattening")
            self.assertIsNone(measurement.warning)
            self.assertAlmostEqual(
                measurement.length_drawing_units or 0.0,
                expected,
                delta=0.003,
            )

    def test_inserted_non_xy_ocs_arc_remains_excluded_from_2d_totals(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inserted-vertical-arc.dxf"
            doc = ezdxf.new("R2013")
            block = doc.blocks.new("VERTICAL_ARC")
            block.add_arc(
                (0, 0),
                5,
                0,
                90,
                dxfattribs={"extrusion": (1, 0, 0)},
            )
            doc.modelspace().add_blockref(
                "VERTICAL_ARC",
                (10, 10),
                dxfattribs={"rotation": 37.0},
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.expanded_entity_count, 1)
            self.assertEqual(report.measured_path_count, 0)
            self.assertIsNone(report.measurements[0].length_drawing_units)
            self.assertIn("Non-XY ARC plane", report.measurements[0].warning or "")

    def test_nonplanar_line_is_not_measured_as_a_2d_path(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nonplanar.dxf"
            doc = ezdxf.new()
            doc.modelspace().add_line((0, 0, 0), (3, 4, 1))
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measured_path_count, 0)
            self.assertIsNone(report.measurements[0].length_drawing_units)
            self.assertTrue(report.measurements[0].warning)


    def test_non_xy_ocs_curves_are_excluded_with_diagnostics(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "vertical-curves.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            msp = doc.modelspace()
            vertical = {"extrusion": (1, 0, 0)}
            msp.add_circle((0, 0), 5, dxfattribs=vertical)
            msp.add_arc((10, 0), 5, 0, 90, dxfattribs=vertical)
            msp.add_lwpolyline(
                [(0, 0), (10, 0)],
                dxfattribs=vertical,
            )
            msp.add_ellipse(
                center=(20, 0),
                major_axis=(5, 0),
                ratio=0.5,
                dxfattribs=vertical,
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.entity_count, 4)
            self.assertEqual(report.measured_path_count, 0)
            self.assertEqual(report.total_length_drawing_units, 0.0)
            self.assertTrue(
                all(item.length_drawing_units is None for item in report.measurements)
            )
            self.assertTrue(
                all(item.warning and "Non-XY" in item.warning for item in report.measurements)
            )

    def test_negative_z_ocs_remains_valid_for_xy_paths(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "negative-z-ocs.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.modelspace().add_circle(
                (0, 0),
                2,
                dxfattribs={"extrusion": (0, 0, -1)},
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measured_path_count, 1)
            self.assertAlmostEqual(report.total_length_drawing_units, 4.0 * math.pi)


    def test_nested_rotated_nonuniform_blocks_preserve_path_length(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested-rotated-scaled.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4

            inner = doc.blocks.new("INNER_TRANSFORM")
            inner.add_line((0, 0), (5, 0))

            outer = doc.blocks.new("OUTER_TRANSFORM")
            outer.add_blockref(
                "INNER_TRANSFORM",
                (7, 3),
                dxfattribs={
                    "xscale": 2.0,
                    "yscale": 1.0,
                    "rotation": 90.0,
                },
            )

            doc.modelspace().add_blockref(
                "OUTER_TRANSFORM",
                (100, 50),
                dxfattribs={
                    "xscale": 3.0,
                    "yscale": 1.0,
                    "rotation": 90.0,
                    "layer": "CUT",
                },
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.entity_count, 1)
            self.assertEqual(report.expanded_entity_count, 1)
            self.assertEqual(report.measured_path_count, 1)
            self.assertEqual(
                report.measurements[0].instance_path,
                ("OUTER_TRANSFORM[0]", "INNER_TRANSFORM[0]"),
            )
            # The inner X scale doubles the 5-unit line. The outer
            # quarter-turn and anisotropic scale preserve that vertical vector.
            self.assertAlmostEqual(report.total_length_drawing_units, 10.0, places=7)
            self.assertEqual(report.measurements[0].layer, "CUT")

    def test_block_base_point_and_reflection_transform_are_respected(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "base-point-reflection.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4

            block = doc.blocks.new("BASEPOINT_PART", base_point=(2, 3, 0))
            block.add_line((2, 3), (5, 7))
            doc.modelspace().add_blockref(
                "BASEPOINT_PART",
                (10, 20),
                dxfattribs={"xscale": -2.0, "yscale": 1.0},
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.expanded_entity_count, 1)
            self.assertEqual(report.measured_path_count, 1)
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                math.sqrt(52.0),
                places=7,
            )

    def test_minsert_nested_transforms_keep_each_instance_length(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested-minsert-transforms.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4

            part = doc.blocks.new("TRANSFORMED_PART")
            part.add_line((0, 0), (3, 4))

            wrapper = doc.blocks.new("ARRAY_WRAPPER")
            wrapper.add_blockref(
                "TRANSFORMED_PART",
                (0, 0),
                dxfattribs={
                    "xscale": 2.0,
                    "yscale": 1.0,
                    "rotation": 90.0,
                },
            )

            insert = doc.modelspace().add_blockref(
                "ARRAY_WRAPPER",
                (0, 0),
                dxfattribs={
                    "xscale": 1.0,
                    "yscale": 2.0,
                    "rotation": 37.0,
                },
            )
            insert.dxf.row_count = 2
            insert.dxf.column_count = 2
            insert.dxf.row_spacing = 20
            insert.dxf.column_spacing = 30
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.entity_count, 1)
            self.assertEqual(report.expanded_entity_count, 4)
            self.assertEqual(report.measured_path_count, 4)
            self.assertEqual(len({item.instance_path for item in report.measurements}), 4)
            self.assertTrue(
                all(
                    item.instance_path[0].startswith("ARRAY_WRAPPER[")
                    and item.instance_path[1] == "TRANSFORMED_PART[0]"
                    for item in report.measurements
                )
            )
            # (3, 4) -> inner X scale (6, 4), inner quarter-turn
            # (-4, 6), then outer Y scale (-4, 12): sqrt(160).
            expected_each = math.sqrt(160.0)
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                expected_each * 4,
                places=7,
            )



    def test_self_referencing_block_is_skipped_without_losing_other_paths(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "self-cycle.dxf"
            doc = ezdxf.new("R2013")
            block = doc.blocks.new("SELF")
            block.add_line((0, 0), (3, 4))
            block.add_blockref("SELF", (10, 0))
            msp = doc.modelspace()
            msp.add_line((0, 10), (0, 15))
            msp.add_blockref("SELF", (0, 0))
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measured_path_count, 2)
            self.assertAlmostEqual(report.total_length_drawing_units, 10.0)
            self.assertTrue(any("Recursive block reference" in item for item in report.warnings))

    def test_indirect_block_cycle_is_skipped_and_valid_sibling_is_measured(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "indirect-cycle.dxf"
            doc = ezdxf.new("R2013")
            block_a = doc.blocks.new("CYCLE_A")
            block_b = doc.blocks.new("CYCLE_B")
            block_a.add_line((0, 0), (6, 0))
            block_a.add_blockref("CYCLE_B", (0, 0))
            block_b.add_line((0, 0), (0, 8))
            block_b.add_blockref("CYCLE_A", (0, 0))
            doc.modelspace().add_blockref("CYCLE_A", (0, 0))
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measured_path_count, 2)
            self.assertAlmostEqual(report.total_length_drawing_units, 14.0)
            self.assertTrue(any("Recursive block reference" in item for item in report.warnings))

    def test_block_depth_limit_reports_truncation_and_preserves_shallow_paths(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deep-blocks.dxf"
            doc = ezdxf.new("R2013")
            leaf = doc.blocks.new("DEPTH_3")
            leaf.add_line((0, 0), (3, 4))
            middle = doc.blocks.new("DEPTH_2")
            middle.add_blockref("DEPTH_3", (0, 0))
            outer = doc.blocks.new("DEPTH_1")
            outer.add_blockref("DEPTH_2", (0, 0))
            msp = doc.modelspace()
            msp.add_line((0, 0), (0, 2))
            msp.add_blockref("DEPTH_1", (0, 0))
            doc.saveas(path)

            allowed = measure_modelspace_paths(path, max_block_depth=3)
            self.assertEqual(allowed.measured_path_count, 2)
            self.assertAlmostEqual(allowed.total_length_drawing_units, 7.0)

            limited = measure_modelspace_paths(path, max_block_depth=2)
            self.assertEqual(limited.measured_path_count, 1)
            self.assertAlmostEqual(limited.total_length_drawing_units, 2.0)
            self.assertTrue(any("Maximum block nesting depth (2)" in item for item in limited.warnings))

    def test_non_path_annotations_are_not_counted_as_cut_paths(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "annotations.dxf"
            doc = ezdxf.new("R2013")
            msp = doc.modelspace()
            msp.add_line((0, 0), (3, 4))
            msp.add_text("LABEL", dxfattribs={"height": 2})
            msp.add_point((10, 10))
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.entity_count, 3)
            self.assertEqual(report.measured_path_count, 1)
            self.assertAlmostEqual(report.total_length_drawing_units, 5.0)
            self.assertEqual(dict(report.expanded_entity_type_counts)["TEXT"], 1)
            self.assertEqual(dict(report.expanded_entity_type_counts)["POINT"], 1)

    def test_transform_logger_skips_are_visible_and_do_not_drop_sibling_geometry(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "transform-warning.dxf"
            doc = ezdxf.new("R2013")
            block = doc.blocks.new("PART_WITH_BAD_ENTITY")
            block.add_line((0, 0), (3, 4))
            doc.modelspace().add_blockref("PART_WITH_BAD_ENTITY", (0, 0))
            doc.saveas(path)

            class FakeLogger:
                def __iter__(self):
                    return iter((SimpleNamespace(msg="entity cannot be transformed"),))

            real_copies = __import__("ezdxf.transform", fromlist=["copies"]).copies

            def copies_with_one_skipped(entities, *, m):
                if entities[0].dxftype() == "LINE":
                    return FakeLogger(), []
                return real_copies(entities, m=m)

            with patch("ezdxf.transform.copies", side_effect=copies_with_one_skipped):
                report = measure_modelspace_paths(path)

            self.assertEqual(report.measured_path_count, 0)
            self.assertTrue(any("entity cannot be transformed" in item for item in report.warnings))



    def test_unmeasured_geometry_types_are_warned_but_annotations_are_ignored(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unsupported-entities.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            msp = doc.modelspace()
            msp.add_line((0, 0), (3, 4))
            msp.add_text("CUT LABEL", dxfattribs={"height": 2})
            msp.add_hatch(color=1)
            msp.add_3dface(
                [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0)]
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)

            self.assertEqual(report.measured_path_count, 1)
            self.assertAlmostEqual(report.total_length_drawing_units, 5.0)
            self.assertTrue(
                any("Unsupported DXF entity type HATCH" in item for item in report.warnings)
            )
            self.assertTrue(
                any("Unsupported DXF entity type 3DFACE" in item for item in report.warnings)
            )
            self.assertFalse(any("Unsupported DXF entity type TEXT" in item for item in report.warnings))



    def test_closed_bulge_polyline_counts_closing_arc_exactly_once(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "closed-bulge.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.modelspace().add_lwpolyline(
                [(0, 0, 1.0), (2, 0, 0.0)],
                format="xyb",
                close=True,
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measured_path_count, 1)
            # One semicircular bulge (pi) plus the straight closing edge (2).
            self.assertAlmostEqual(report.total_length_drawing_units, math.pi + 2.0, places=9)

    def test_arc_crossing_zero_degrees_uses_short_sweep(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "arc-wrap.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.modelspace().add_arc((0, 0), 10, 350, 10)
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measured_path_count, 1)
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                10.0 * math.radians(20.0),
                places=9,
            )

    def test_partial_ellipse_uses_its_parameter_interval(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "partial-ellipse.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.modelspace().add_ellipse(
                center=(0, 0),
                major_axis=(2, 0),
                ratio=0.5,
                start_param=0.0,
                end_param=math.pi / 2.0,
            )
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measured_path_count, 1)
            self.assertEqual(report.measurements[0].method, "adaptive_simpson")
            # Quarter ellipse with semi-axes 2 and 1.
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                2.422112055136919,
                places=6,
            )



    def test_combined_realistic_drawing_preserves_layers_nested_blocks_and_units(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "combined-workshop-part.dxf"
            doc = ezdxf.new("R2013")
            # Inches are intentional: every reported millimeter value must be
            # converted from the drawing's source units, not assumed to be mm.
            doc.header["$INSUNITS"] = 1
            doc.layers.new("CUT", dxfattribs={"color": 1})
            doc.layers.new("ENGRAVE", dxfattribs={"color": 3})

            inner = doc.blocks.new("INNER_DETAIL")
            inner.add_line((0, 0), (3, 4))  # 5 in; inherited layer 0

            outer = doc.blocks.new("OUTER_PART")
            outer.add_blockref(
                "INNER_DETAIL",
                (10, 0),
                dxfattribs={"xscale": 2.0},
            )

            msp = doc.modelspace()
            msp.add_line((0, 0), (3, 4), dxfattribs={"layer": "CUT"})
            msp.add_arc(
                (10, 10), 2, 0, 90, dxfattribs={"layer": "CUT"}
            )
            msp.add_lwpolyline(
                [(0, 0), (3, 0), (3, 4), (0, 4)],
                close=True,
                dxfattribs={"layer": "CUT"},
            )
            msp.add_circle((20, 20), 1, dxfattribs={"layer": "ENGRAVE"})
            msp.add_blockref("OUTER_PART", (30, 30), dxfattribs={"layer": "CUT"})
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            by_layer = {item.layer: item for item in report.by_layer}

            self.assertEqual(report.entity_count, 5)
            self.assertEqual(report.expanded_entity_count, 5)
            self.assertEqual(report.measured_path_count, 5)
            self.assertEqual(set(by_layer), {"CUT", "ENGRAVE"})
            self.assertAlmostEqual(
                by_layer["CUT"].total_length_drawing_units,
                19.0 + math.sqrt(52.0) + math.pi,
                places=8,
            )
            self.assertAlmostEqual(
                by_layer["ENGRAVE"].total_length_drawing_units,
                2.0 * math.pi,
                places=8,
            )
            expected_total = 19.0 + math.sqrt(52.0) + 3.0 * math.pi
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                expected_total,
                places=8,
            )
            self.assertAlmostEqual(
                report.total_length_mm,
                expected_total * 25.4,
                places=7,
            )
            nested = next(
                item for item in report.measurements
                if item.instance_path
            )
            self.assertEqual(nested.layer, "CUT")
            self.assertEqual(
                nested.instance_path,
                ("OUTER_PART[0]", "INNER_DETAIL[0]"),
            )
            self.assertAlmostEqual(nested.length_drawing_units, math.sqrt(52.0), places=8)



    def test_seeded_generated_geometry_matches_independent_length_formulas(self) -> None:
        import random
        import ezdxf

        rng = random.Random(20261229)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "generated-geometry.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.layers.new("CUT_A")
            doc.layers.new("CUT_B")
            msp = doc.modelspace()
            expected_by_layer = {"CUT_A": 0.0, "CUT_B": 0.0}

            for index in range(80):
                layer = "CUT_A" if index % 2 == 0 else "CUT_B"
                x, y = rng.uniform(-500, 500), rng.uniform(-500, 500)
                if index % 4 == 0:
                    dx, dy = rng.uniform(-40, 40), rng.uniform(-40, 40)
                    msp.add_line(
                        (x, y), (x + dx, y + dy),
                        dxfattribs={"layer": layer},
                    )
                    expected = math.hypot(dx, dy)
                elif index % 4 == 1:
                    radius = rng.uniform(0.1, 80)
                    msp.add_circle(
                        (x, y), radius,
                        dxfattribs={"layer": layer},
                    )
                    expected = 2.0 * math.pi * radius
                elif index % 4 == 2:
                    radius = rng.uniform(0.1, 80)
                    start = rng.uniform(0, 300)
                    sweep = rng.uniform(0.1, 59.9)
                    msp.add_arc(
                        (x, y), radius, start, start + sweep,
                        dxfattribs={"layer": layer},
                    )
                    expected = radius * math.radians(sweep)
                else:
                    dx, dy = rng.uniform(1, 50), rng.uniform(1, 50)
                    bulge = rng.uniform(-1.5, 1.5)
                    msp.add_lwpolyline(
                        [(x, y, bulge), (x + dx, y + dy, 0.0)],
                        format="xyb",
                        dxfattribs={"layer": layer},
                    )
                    chord = math.hypot(dx, dy)
                    magnitude = abs(bulge)
                    expected = (
                        chord if magnitude < 1e-14
                        else chord * (1.0 + magnitude * magnitude)
                        * math.atan(magnitude) / magnitude
                    )
                expected_by_layer[layer] += expected

            doc.saveas(path)
            report = measure_modelspace_paths(path)
            actual_by_layer = {
                item.layer: item.total_length_drawing_units
                for item in report.by_layer
            }
            self.assertEqual(report.entity_count, 80)
            self.assertEqual(report.measured_path_count, 80)
            self.assertEqual(set(actual_by_layer), {"CUT_A", "CUT_B"})
            for layer in expected_by_layer:
                self.assertAlmostEqual(
                    actual_by_layer[layer], expected_by_layer[layer], places=7
                )
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                sum(expected_by_layer.values()),
                places=7,
            )
            self.assertAlmostEqual(
                report.total_length_mm,
                sum(expected_by_layer.values()),
                places=7,
            )



    def test_generated_block_instances_preserve_lengths_under_rigid_and_uniform_transforms(self) -> None:
        import random
        import ezdxf

        rng = random.Random(20261230)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "transform-invariance.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            block = doc.blocks.new("TRANSFORM_PROBE")
            block.add_line((-7, 2), (11, -10))
            block.add_circle((3, 5), 4.25)
            block.add_arc((-2, 8), 6.5, 17, 203)
            block.add_lwpolyline(
                [(-4, -3, 0.35), (8, 1, -0.8), (5, 9, 0.0)],
                format="xyb",
            )

            base_length = (
                math.hypot(18, -12)
                + 2.0 * math.pi * 4.25
                + 6.5 * math.radians(186)
                + math.hypot(12, 4) * (1 + 0.35**2) * math.atan(0.35) / 0.35
                + math.hypot(-3, 8) * (1 + 0.8**2) * math.atan(0.8) / 0.8
            )
            msp = doc.modelspace()
            expected_total = 0.0
            scales = (0.05, 0.2, 0.75, 1.0, 1.7, 4.0, 12.0)
            for index in range(35):
                scale = scales[index % len(scales)]
                rotation = rng.uniform(-1440.0, 1440.0)
                insert = msp.add_blockref(
                    "TRANSFORM_PROBE",
                    (rng.uniform(-1e5, 1e5), rng.uniform(-1e5, 1e5)),
                    dxfattribs={
                        "xscale": -scale if index % 5 == 0 else scale,
                        "yscale": scale,
                        "rotation": rotation,
                    },
                )
                expected_total += base_length * scale

            doc.saveas(path)
            report = measure_modelspace_paths(path)
            self.assertEqual(report.entity_count, 35)
            self.assertEqual(report.expanded_entity_count, 140)
            self.assertEqual(report.measured_path_count, 140)
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                expected_total,
                delta=max(1e-7, expected_total * 1e-10),
            )
            self.assertAlmostEqual(
                report.total_length_mm,
                expected_total,
                delta=max(1e-7, expected_total * 1e-10),
            )



    def test_extreme_coordinate_magnitudes_preserve_small_and_large_lengths(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "extreme-coordinate-ranges.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            msp = doc.modelspace()

            cases = (
                # Tiny geometry near the origin.
                (0.0, 0.0, 3e-9, 4e-9),
                # Small geometry translated far from the origin.
                (1e9, -1e9, 0.125, 0.25),
                # Sub-unit geometry at a very large coordinate magnitude.
                (1e12, -1e12, 0.125, 0.25),
                # Large geometry, to expose overflow or scale-sensitive errors.
                (-1e12, 1e12, 3e8, 4e8),
            )
            expected = 0.0
            for x, y, dx, dy in cases:
                msp.add_line((x, y), (x + dx, y + dy))
                expected += math.hypot(dx, dy)

            # Radius is independent of the center coordinates in DXF; these
            # circles probe tiny and huge lengths at translated positions.
            msp.add_circle((1e12, 1e12), 1e-5)
            expected += 2.0 * math.pi * 1e-5
            msp.add_circle((-1e12, -1e12), 2e8)
            expected += 2.0 * math.pi * 2e8

            doc.saveas(path)
            report = measure_modelspace_paths(path)
            self.assertEqual(report.entity_count, 6)
            self.assertEqual(report.measured_path_count, 6)
            self.assertAlmostEqual(
                report.total_length_drawing_units,
                expected,
                delta=max(1e-7, expected * 2e-12),
            )
            self.assertAlmostEqual(
                report.total_length_mm,
                expected,
                delta=max(1e-7, expected * 2e-12),
            )


    def test_ellipse_extreme_aspect_ratios_and_parameter_spans_match_independent_simpson_reference(self) -> None:
        import ezdxf

        def reference_length(a: float, b: float, start: float, end: float) -> float:
            # Composite Simpson reference, independent from the production
            # adaptive integrator.  A dense fixed grid handles high eccentricity.
            intervals = 65536
            if intervals % 2:
                intervals += 1
            step = (end - start) / intervals
            def speed(angle: float) -> float:
                return math.hypot(a * math.sin(angle), b * math.cos(angle))
            total = speed(start) + speed(end)
            for index in range(1, intervals):
                total += (4.0 if index % 2 else 2.0) * speed(start + index * step)
            return total * step / 3.0

        cases = (
            (1000.0, 5.0, 0.0, 2.0 * math.pi),
            (250.0, 2.5, 0.0, math.pi / 2.0),
            (40.0, 20.0, 0.37, 5.81),
            (3.0, 2.985, 1.2, 1.2005),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ellipse-stress.dxf"
            doc = ezdxf.new("R2013")
            msp = doc.modelspace()
            expected = []
            for a, b, start, end in cases:
                msp.add_ellipse(
                    center=(0, 0), major_axis=(a, 0), ratio=b / a,
                    start_param=start, end_param=end,
                )
                expected.append(reference_length(a, b, start, end))
            doc.saveas(path)

            report = measure_modelspace_paths(path)
            self.assertEqual(report.measured_path_count, len(cases))
            for measured, reference in zip(report.measurements, expected):
                self.assertEqual(measured.method, "adaptive_simpson")
                self.assertAlmostEqual(
                    measured.length_drawing_units, reference,
                    delta=max(2e-7, reference * 2e-9),
                )

    def test_spline_stress_shapes_and_tighter_tolerance_do_not_reduce_accuracy(self) -> None:
        import ezdxf

        control_sets = (
            # Very narrow loop, long shallow curve, and sharp multi-turn bends.
            [(0, 0), (0.02, 80), (0.04, -80), (0.06, 80), (0.08, 0)],
            [(0, 0), (250, 0.001), (500, -0.001), (750, 0.001), (1000, 0)],
            [(0, 0), (30, 120), (-25, 150), (35, -130), (0, 0)],
            [(0, 0), (1, 1e-8), (2, -1e-8), (3, 1e-8), (4, 0)],
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spline-stress.dxf"
            doc = ezdxf.new("R2013")
            msp = doc.modelspace()
            for points in control_sets:
                msp.add_open_spline(points, degree=3)
            doc.saveas(path)

            coarse = measure_modelspace_paths(path, spline_tolerance=0.05)
            fine = measure_modelspace_paths(path, spline_tolerance=0.002)
            reference = measure_modelspace_paths(path, spline_tolerance=0.0001)
            self.assertEqual(coarse.measured_path_count, len(control_sets))
            self.assertEqual(fine.measured_path_count, len(control_sets))
            self.assertEqual(reference.measured_path_count, len(control_sets))
            for coarse_item, fine_item, reference_item in zip(
                coarse.measurements, fine.measurements, reference.measurements
            ):
                self.assertGreaterEqual(
                    fine_item.length_drawing_units + 1e-10,
                    coarse_item.length_drawing_units,
                )
                self.assertGreaterEqual(
                    reference_item.length_drawing_units + 1e-10,
                    fine_item.length_drawing_units,
                )
                self.assertLessEqual(
                    reference_item.length_drawing_units - fine_item.length_drawing_units,
                    max(0.08, reference_item.length_drawing_units * 0.002),
                )
                self.assertTrue(math.isfinite(reference_item.length_drawing_units))


    def test_entity_inventory_and_path_measurements_share_source_identity(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inventory-measurement-contract.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.layers.new("CUT")
            block = doc.blocks.new("CONTRACT_BLOCK")
            block.add_line((0, 0), (3, 4), dxfattribs={"layer": "0"})
            msp = doc.modelspace()
            msp.add_line((0, 0), (3, 4), dxfattribs={"layer": "CUT"})
            msp.add_circle((10, 10), 2, dxfattribs={"layer": "CUT"})
            msp.add_arc((20, 20), 3, 0, 90, dxfattribs={"layer": "CUT"})
            msp.add_lwpolyline(
                [(0, 0), (3, 0), (3, 4)], dxfattribs={"layer": "CUT"}
            )
            msp.add_ellipse(
                center=(30, 30), major_axis=(4, 0), ratio=0.5,
                start_param=0, end_param=math.pi / 2,
                dxfattribs={"layer": "CUT"},
            )
            msp.add_text("LABEL", dxfattribs={"height": 2, "layer": "NOT_PATH"})
            insert = msp.add_blockref("CONTRACT_BLOCK", (40, 40), dxfattribs={"layer": "CUT"})
            doc.saveas(path)

            inventory = inspect_modelspace_entities(path)
            report = measure_modelspace_paths(path)

            self.assertEqual(inventory.modelspace_entity_count, 7)
            self.assertEqual(report.entity_count, inventory.modelspace_entity_count)
            self.assertEqual(report.expanded_entity_count, 7)
            self.assertEqual(report.measured_path_count, 6)
            source_by_index = {record.source_index: record for record in inventory.records}
            self.assertEqual(len(source_by_index), inventory.modelspace_entity_count)

            # Every measured path must point back to the exact source entity.
            # For an expanded block leaf, the source identity is its INSERT.
            for measurement in report.measurements:
                source = source_by_index[measurement.source_index]
                self.assertEqual(measurement.handle, source.handle)
                self.assertEqual(measurement.layer, source.layer)
                if source.entity_type == "INSERT":
                    self.assertEqual(measurement.entity_type, "LINE")
                    self.assertEqual(source.handle, insert.dxf.handle)
                    self.assertEqual(measurement.layer, "CUT")
                elif source.entity_type == "TEXT":
                    self.assertIsNone(measurement.length_drawing_units)
                    self.assertIsNone(source.geometry)
                    self.assertEqual(measurement.layer, "NOT_PATH")
                else:
                    self.assertEqual(measurement.entity_type, source.entity_type)
                    self.assertIsNotNone(source.geometry)
                    self.assertEqual(measurement.layer, "CUT")

            text_record = next(record for record in inventory.records if record.entity_type == "TEXT")
            self.assertIsNone(text_record.geometry)
            self.assertEqual(text_record.layer, "NOT_PATH")


    def test_legacy_and_modern_dxf_versions_preserve_realistic_workshop_geometry(self) -> None:
        import ezdxf

        expected_total = 5.0 + 5.0 * math.pi + math.sqrt(52.0)
        with tempfile.TemporaryDirectory() as tmp:
            for version in ("R12", "R2018"):
                with self.subTest(version=version):
                    path = Path(tmp) / f"compat-{version.lower()}.dxf"
                    doc = ezdxf.new(version)
                    doc.header["$INSUNITS"] = 4
                    doc.layers.new("CUT")
                    doc.layers.new("ENGRAVE")
                    block = doc.blocks.new("BRACKET")
                    block.add_line((0, 0), (3, 4), dxfattribs={"layer": "0"})
                    msp = doc.modelspace()
                    msp.add_line((0, 0), (3, 4), dxfattribs={"layer": "CUT"})
                    msp.add_circle((20, 20), 2, dxfattribs={"layer": "ENGRAVE"})
                    msp.add_arc((40, 20), 2, 0, 90, dxfattribs={"layer": "CUT"})
                    msp.add_blockref(
                        "BRACKET", (60, 20),
                        dxfattribs={"layer": "CUT", "xscale": 2.0},
                    )
                    msp.add_text(
                        "PART LABEL",
                        dxfattribs={"height": 2, "layer": "ANNOTATION"},
                    )
                    doc.saveas(path)

                    # Re-open through the same parser used by production.
                    inventory = inspect_modelspace_entities(path)
                    report = measure_modelspace_paths(path, unit_override_code=4)
                    self.assertEqual(inventory.modelspace_entity_count, 5)
                    self.assertEqual(report.entity_count, 5)
                    self.assertEqual(report.measured_path_count, 4)
                    self.assertAlmostEqual(
                        report.total_length_drawing_units,
                        expected_total,
                        places=7,
                    )
                    self.assertAlmostEqual(
                        report.total_length_mm, expected_total, places=7
                    )
                    self.assertEqual(
                        {record.entity_type for record in inventory.records},
                        {"LINE", "CIRCLE", "ARC", "INSERT", "TEXT"},
                    )
                    self.assertEqual(
                        {item.layer for item in report.by_layer},
                        {"CUT", "ENGRAVE"},
                    )
                    self.assertTrue(
                        any(item.entity_type == "LINE" and item.instance_path
                            for item in report.measurements)
                    )


    def test_large_flat_drawing_measures_all_paths_with_bounded_runtime_and_memory(self) -> None:
        import ezdxf

        entity_total = 6000
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "large-flat-workshop.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.layers.new("CUT")
            doc.layers.new("ENGRAVE")
            msp = doc.modelspace()
            for index in range(entity_total):
                layer = "CUT" if index % 2 == 0 else "ENGRAVE"
                x = float(index % 100)
                y = float(index // 100)
                msp.add_line(
                    (x, y), (x + 3.0, y + 4.0),
                    dxfattribs={"layer": layer},
                )
            doc.saveas(path)

            started = time.perf_counter()
            report = measure_modelspace_paths(
                path, max_entities=entity_total, include_measurements=False
            )
            elapsed = time.perf_counter() - started

            self.assertEqual(report.entity_count, entity_total)
            self.assertEqual(report.expanded_entity_count, entity_total)
            self.assertEqual(report.measured_path_count, entity_total)
            self.assertAlmostEqual(
                report.total_length_drawing_units, entity_total * 5.0, places=7
            )
            self.assertEqual(report.measurements, ())
            self.assertEqual(
                {layer.layer for layer in report.by_layer}, {"CUT", "ENGRAVE"}
            )
            # A generous ceiling catches accidental quadratic behavior while
            # leaving room for slower hosted CI runners.
            self.assertLess(elapsed, 15.0, f"6000-line DXF took {elapsed:.2f}s")

    def test_large_drawing_entity_limit_fails_before_partial_measurement(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "over-limit.dxf"
            doc = ezdxf.new("R2013")
            msp = doc.modelspace()
            for index in range(101):
                msp.add_line((index, 0), (index + 1, 0))
            doc.saveas(path)

            with self.assertRaisesRegex(DxfImportError, "entity limit"):
                measure_modelspace_paths(path, max_entities=100)


    def test_nested_block_heavy_drawing_expands_and_measures_all_leaf_paths(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested-block-heavy.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            part = doc.blocks.new("PART")
            for index in range(10):
                part.add_line((0, index), (3, index + 4))
            assembly = doc.blocks.new("ASSEMBLY")
            for index in range(5):
                assembly.add_blockref("PART", (index * 10, 0))
            msp = doc.modelspace()
            for index in range(20):
                msp.add_blockref("ASSEMBLY", (index * 100, 0))
            doc.saveas(path)

            started = time.perf_counter()
            report = measure_modelspace_paths(
                path, max_entities=2000, include_measurements=False
            )
            elapsed = time.perf_counter() - started

            self.assertEqual(report.entity_count, 20)
            self.assertEqual(report.measured_path_count, 1000)
            self.assertAlmostEqual(
                report.total_length_drawing_units, 1000 * math.sqrt(25.0),
                places=7,
            )
            self.assertEqual(report.measurements, ())
            self.assertLess(elapsed, 15.0, f"nested DXF took {elapsed:.2f}s")


    def test_unit_override_rejects_boolean_non_integer_and_unknown_codes(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unit-override-validation.dxf"
            doc = ezdxf.new("R2013")
            doc.modelspace().add_line((0, 0), (3, 4))
            doc.saveas(path)

            for value in (True, False, 1.5, "4", 0, 999):
                with self.subTest(unit_override_code=value):
                    with self.assertRaises(ValueError):
                        measure_modelspace_paths(path, unit_override_code=value)

            valid = measure_modelspace_paths(path, unit_override_code=4)
            self.assertAlmostEqual(valid.total_length_mm or 0.0, 5.0)


if __name__ == "__main__":
    unittest.main()
