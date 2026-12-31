"""Regression tests for per-sheet DXF export and re-import validation."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.nesting import nest_parts_multi_sheet
from lasercalc_engine.nesting.dxf_import import import_dxf_geometry
from lasercalc_engine.nesting.dxf_export import (
    DxfExportCancelledError,
    DxfExportError,
    export_nesting_result,
    verify_exported_sheet,
)
from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.topology import ValidatedContour


def contour(points, handle, layer, color, true_color=None):
    coordinates = tuple(Point2D(x, y) for x, y in points)
    area = 0.0
    for left, right in zip(coordinates, coordinates[1:]):
        area += left.x_mm * right.y_mm - right.x_mm * left.y_mm
    area = abs(area) / 2.0
    return ValidatedContour(
        points=coordinates,
        area_mm2=area,
        bounds_mm=(
            min(point.x_mm for point in coordinates),
            min(point.y_mm for point in coordinates),
            max(point.x_mm for point in coordinates),
            max(point.y_mm for point in coordinates),
        ),
        source_entity_type="LWPOLYLINE",
        source_handle=handle,
        source_layer=layer,
        source_color_index=color,
        source_true_color=true_color,
        source_file_name="sample_part.dxf",
        source_index=0,
        instance_path=("PART_BLOCK",),
    )


def sample_result():
    outer = contour(
        [(0, 0), (20, 0), (20, 20), (0, 20), (0, 0)],
        "A1", "CUT_OUTER", 1,
    )
    void = contour(
        [(5, 5), (15, 5), (15, 15), (5, 15), (5, 5)],
        "A2", "CUT_HOLES", 3,
    )
    part = PartGeometry(outer=outer, internal_voids=(void,))
    return nest_parts_multi_sheet(
        [part],
        sheet_width_mm=40,
        sheet_height_mm=40,
        edge_margin_mm=1,
        spacing_mm=0.1,
        rotation_step_degrees=90,
    )


class NestingDxfExportTests(unittest.TestCase):
    def test_nested_insert_byblock_color_is_inherited_from_top_level_insert(self):
        import ezdxf
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "nested_byblock.dxf"
            doc = ezdxf.new("R2010")
            shape = doc.blocks.new("SHAPE")
            shape.add_lwpolyline([(0, 0), (10, 0), (10, 10), (0, 10)], close=True, dxfattribs={"layer": "0", "color": 0})
            part_block = doc.blocks.new("PART")
            part_block.add_blockref("SHAPE", (0, 0), dxfattribs={"layer": "0", "color": 0})
            doc.modelspace().add_blockref("PART", (0, 0), dxfattribs={"layer": "0", "color": 5})
            doc.header["$INSUNITS"] = 4
            doc.saveas(source)
            report = import_dxf_geometry(source, tolerance_mm=0.05)
            self.assertTrue(report.ready_for_nesting)
            self.assertEqual(len(report.paths), 1)
            self.assertEqual(report.paths[0].color_index, 5)
    def test_preserve_layers_colors_exports_one_verified_file_and_manifest(self):
        result = sample_result()
        self.assertTrue(result.complete)
        with tempfile.TemporaryDirectory() as directory:
            report = export_nesting_result(
                result, directory, job_name="sample job",
                mode="preserve_source_layers_colors",
            )
            self.assertEqual(len(report.sheets), 1)
            self.assertTrue(report.sheets[0].verified)
            self.assertEqual(report.total_entities, 2)
            import ezdxf
            doc = ezdxf.readfile(Path(directory) / report.sheets[0].file_name)
            self.assertEqual(int(doc.header["$INSUNITS"]), 4)
            entities = list(doc.modelspace())
            self.assertEqual([entity.dxf.layer for entity in entities], ["CUT_OUTER", "CUT_HOLES"])
            self.assertEqual([entity.dxf.color for entity in entities], [1, 3])
            manifest = json.loads((Path(directory) / report.manifest_file).read_text(encoding="utf-8"))
            self.assertEqual(manifest["sheet_count"], 1)
            self.assertEqual(
                manifest["sheets"][0]["sha256"],
                hashlib.sha256((Path(directory) / report.sheets[0].file_name).read_bytes()).hexdigest(),
            )
            self.assertEqual(manifest["sheets"][0]["parts"][0]["source_file_name"], "sample_part.dxf")
            self.assertEqual(manifest["sheets"][0]["parts"][0]["contour_count"], 2)
            self.assertEqual(
                [item["source_layer"] for item in manifest["sheets"][0]["parts"][0]["contours"]],
                ["CUT_OUTER", "CUT_HOLES"],
            )

    def test_standardized_layer_mode_requires_explicit_mapping(self):
        result = sample_result()
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(DxfExportError):
                export_nesting_result(
                    result, directory, job_name="standard",
                    mode="standardized_layers",
                )
            report = export_nesting_result(
                result, directory, job_name="standard",
                mode="standardized_layers",
                standard_layer_map={"cut": {"layer": "LASER_CUT", "color_index": 5}},
            )
            import ezdxf
            doc = ezdxf.readfile(Path(directory) / report.sheets[0].file_name)
            self.assertEqual({entity.dxf.layer for entity in doc.modelspace()}, {"LASER_CUT"})
            self.assertEqual({entity.dxf.color for entity in doc.modelspace()}, {5})

    def test_export_never_overwrites_existing_outputs(self):
        result = sample_result()
        with tempfile.TemporaryDirectory() as directory:
            export_nesting_result(result, directory, job_name="no_overwrite")
            with self.assertRaises(DxfExportError):
                export_nesting_result(result, directory, job_name="no_overwrite")

    def test_partial_layout_cannot_be_exported(self):
        result = sample_result()
        from dataclasses import replace
        incomplete = replace(result, unplaced_parts=(
            type("Unplaced", (), {"part_index": 9, "code": "not_fit", "message": "test"})(),
        ))
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(DxfExportError):
                export_nesting_result(incomplete, directory, job_name="partial")

    def test_export_cancellation_publishes_no_partial_files(self):
        result = sample_result()
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(DxfExportCancelledError):
                export_nesting_result(
                    result,
                    directory,
                    job_name="cancelled",
                    cancel_check=lambda: True,
                )
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_reimport_validator_rejects_corrupted_output(self):
        result = sample_result()
        with tempfile.TemporaryDirectory() as directory:
            report = export_nesting_result(result, directory, job_name="verify")
            path = Path(directory) / report.sheets[0].file_name
            import ezdxf
            doc = ezdxf.readfile(path)
            entity = list(doc.modelspace())[0]
            entity.set_points([(0, 0), (19, 0), (20, 20), (0, 20)], format="xy")
            doc.saveas(path)
            with self.assertRaises(DxfExportError):
                verify_exported_sheet(path, result.sheets[0])


    def test_reimport_validator_rejects_layer_or_color_drift(self):
        result = sample_result()
        with tempfile.TemporaryDirectory() as directory:
            report = export_nesting_result(result, directory, job_name="metadata")
            path = Path(directory) / report.sheets[0].file_name
            import ezdxf
            doc = ezdxf.readfile(path)
            entity = list(doc.modelspace())[0]
            entity.dxf.layer = "WRONG_LAYER"
            doc.saveas(path)
            with self.assertRaisesRegex(DxfExportError, "layer mismatch"):
                verify_exported_sheet(path, result.sheets[0])

        with tempfile.TemporaryDirectory() as directory:
            report = export_nesting_result(result, directory, job_name="color")
            path = Path(directory) / report.sheets[0].file_name
            doc = ezdxf.readfile(path)
            entity = list(doc.modelspace())[0]
            entity.dxf.color = 7
            doc.saveas(path)
            with self.assertRaisesRegex(DxfExportError, "color index mismatch"):
                verify_exported_sheet(path, result.sheets[0])

    def test_reimport_validator_rejects_non_finite_tolerance(self):
        result = sample_result()
        with tempfile.TemporaryDirectory() as directory:
            report = export_nesting_result(result, directory, job_name="tolerance")
            path = Path(directory) / report.sheets[0].file_name
            for tolerance in (float("nan"), float("inf"), float("-inf")):
                with self.assertRaisesRegex(DxfExportError, "positive finite"):
                    verify_exported_sheet(path, result.sheets[0], tolerance_mm=tolerance)


    def test_open_operation_paths_are_blocked_instead_of_silently_dropped(self):
        import ezdxf
        from lasercalc_engine.nesting import group_closed_contours

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "mixed_open_path.dxf"
            doc = ezdxf.new("R2010")
            doc.header["$INSUNITS"] = 4
            doc.layers.new("CUT")
            doc.layers.new("ENGRAVE")
            doc.modelspace().add_lwpolyline(
                [(0, 0), (20, 0), (20, 20), (0, 20)], close=True,
                dxfattribs={"layer": "CUT"},
            )
            doc.modelspace().add_line((2, 2), (18, 2), dxfattribs={"layer": "ENGRAVE"})
            doc.saveas(source)

            imported = import_dxf_geometry(source, tolerance_mm=0.05)
            self.assertTrue(imported.ready_for_nesting)
            grouped = group_closed_contours(imported.paths)
            self.assertFalse(grouped.ready)
            self.assertTrue(any(item.code == "open_path" for item in grouped.diagnostics))
            self.assertEqual(len(grouped.parts), 1)


    def test_full_import_nest_export_keeps_source_dxf_byte_for_byte_unchanged(self):
        import hashlib
        import ezdxf
        from lasercalc_engine.nesting import group_closed_contours, nest_parts_optimized

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "workshop-source.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.layers.new("CUT_PROFILE", dxfattribs={"color": 1})
            doc.modelspace().add_lwpolyline(
                [(0, 0), (30, 0), (30, 20), (0, 20)],
                close=True,
                dxfattribs={"layer": "CUT_PROFILE"},
            )
            doc.saveas(source)
            before = hashlib.sha256(source.read_bytes()).hexdigest()

            imported = import_dxf_geometry(source, tolerance_mm=0.05)
            self.assertTrue(imported.ready_for_nesting)
            grouped = group_closed_contours(imported.paths)
            self.assertTrue(grouped.ready)
            result = nest_parts_optimized(
                grouped.parts,
                sheet_width_mm=50,
                sheet_height_mm=40,
                edge_margin_mm=1,
                spacing_mm=0.1,
                rotation_step_degrees=90,
            )
            self.assertTrue(result.complete)
            report = export_nesting_result(result, directory, job_name="source_immutable")
            self.assertTrue(all(item.verified for item in report.sheets))
            after = hashlib.sha256(source.read_bytes()).hexdigest()

            self.assertEqual(before, after)
            manifest = json.loads(
                (Path(directory) / report.manifest_file).read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["sheet_count"], len(result.sheets))
            self.assertEqual(manifest["sheets"][0]["parts"][0]["source_file_name"], source.name)


    def test_reimport_validator_rejects_true_color_drift(self):
        outer = contour(
            [(0, 0), (20, 0), (20, 20), (0, 20), (0, 0)],
            "A1", "CUT_OUTER", 1, true_color=0x00FF00,
        )
        part = PartGeometry(outer=outer, internal_voids=())
        result = nest_parts_multi_sheet(
            [part], sheet_width_mm=40, sheet_height_mm=40,
            edge_margin_mm=1, spacing_mm=0.1, rotation_step_degrees=90,
        )
        with tempfile.TemporaryDirectory() as directory:
            report = export_nesting_result(result, directory, job_name="true_color")
            path = Path(directory) / report.sheets[0].file_name
            import ezdxf
            doc = ezdxf.readfile(path)
            entity = list(doc.modelspace())[0]
            entity.dxf.true_color = 0x0000FF
            doc.saveas(path)
            with self.assertRaisesRegex(DxfExportError, "true color mismatch"):
                verify_exported_sheet(path, result.sheets[0])


if __name__ == "__main__":
    unittest.main()
