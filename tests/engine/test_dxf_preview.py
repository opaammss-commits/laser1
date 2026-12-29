"""Safety and geometry tests for bounded DXF preview payloads."""
from __future__ import annotations

import hashlib
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.dxf.preview import build_dxf_preview  # noqa: E402


class DxfPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import ezdxf  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("ezdxf geometry extra is not installed")

    def _drawing(self, directory: str) -> Path:
        import ezdxf

        target = Path(directory) / "preview.dxf"
        doc = ezdxf.new("R2013")
        doc.header["$INSUNITS"] = 4
        msp = doc.modelspace()
        msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "CUT"})
        msp.add_circle((20, 20), 5, dxfattribs={"layer": "CIRCLE"})
        msp.add_arc((40, 0), 5, 0, 90, dxfattribs={"layer": "ARC"})
        msp.add_lwpolyline(
            [(0, 30, 1.0), (10, 30, 0.0)],
            format="xyb",
            dxfattribs={"layer": "BULGE"},
        )
        block = doc.blocks.new("PART")
        block.add_line((0, 0), (4, 0), dxfattribs={"layer": "0"})
        msp.add_blockref("PART", (50, 50), dxfattribs={"layer": "BLOCK"})
        doc.saveas(target)
        return target

    def test_preview_contains_finite_xy_geometry_and_expanded_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = build_dxf_preview(self._drawing(tmp))
        self.assertEqual(result["preview_version"], "dxf-preview-v1")
        self.assertEqual(result["coordinate_space"], "WCS_XY")
        self.assertTrue(result["unit"]["is_resolved"])
        self.assertGreaterEqual(result["path_count"], 5)
        self.assertGreater(result["point_count"], result["path_count"])
        self.assertTrue(any(item["layer"] == "BLOCK" for item in result["paths"]))
        self.assertEqual(result["bounds"]["min_x"], 0.0)
        self.assertGreaterEqual(result["bounds"]["max_x"], 54.0)
        for item in result["paths"]:
            self.assertGreaterEqual(len(item["points"]), 2)
            for point in item["points"]:
                self.assertEqual(len(point), 2)
                self.assertTrue(all(math.isfinite(value) for value in point))

    def test_preview_respects_point_and_path_caps(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "many-lines.dxf"
            doc = ezdxf.new()
            msp = doc.modelspace()
            for index in range(20):
                msp.add_line((0, index), (100, index))
            doc.saveas(path)
            limited = build_dxf_preview(path, max_paths=3, max_points=100)
        self.assertEqual(limited["path_count"], 3)
        self.assertTrue(limited["truncated"])
        self.assertLessEqual(limited["point_count"], 100)

    def test_invalid_tolerance_and_limits_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._drawing(tmp)
            for value in (0, -1, float("nan"), float("inf"), True, 10.1):
                with self.subTest(tolerance=value):
                    with self.assertRaises(ValueError):
                        build_dxf_preview(path, tolerance=value)
            with self.assertRaises(ValueError):
                build_dxf_preview(path, max_paths=10_001)
            with self.assertRaises(ValueError):
                build_dxf_preview(path, max_points=50_001)

    def test_constant_z_plane_is_projected_but_tilted_geometry_is_skipped(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "planes.dxf"
            doc = ezdxf.new()
            msp = doc.modelspace()
            msp.add_line((0, 0, 5), (10, 0, 5), dxfattribs={"layer": "FLAT"})
            msp.add_line((0, 1, 0), (10, 1, 2), dxfattribs={"layer": "TILTED"})
            doc.saveas(path)
            result = build_dxf_preview(path)
        self.assertEqual(result["path_count"], 1)
        self.assertEqual(result["paths"][0]["layer"], "FLAT")
        self.assertTrue(any("non-planar" in warning for warning in result["warnings"]))

    def test_extreme_coordinates_are_skipped_before_svg_bounds_overflow(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "extreme-coordinates.dxf"
            doc = ezdxf.new()
            msp = doc.modelspace()
            msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "NORMAL"})
            msp.add_line((1e15, 0), (1e15 + 10, 0), dxfattribs={"layer": "EXTREME"})
            doc.saveas(path)
            result = build_dxf_preview(path)
        self.assertEqual(result["path_count"], 1)
        self.assertEqual(result["paths"][0]["layer"], "NORMAL")
        self.assertTrue(all(math.isfinite(value) for value in result["bounds"].values()))
        self.assertTrue(any("coordinate exceeds the preview safety limit" in warning for warning in result["warnings"]))

    def test_unresolved_units_remain_explicit(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unitless.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 0
            doc.modelspace().add_line((1, 2), (3, 4))
            doc.saveas(path)
            result = build_dxf_preview(path)
        self.assertFalse(result["unit"]["is_resolved"])
        self.assertEqual(result["unit"]["millimeters_per_unit"], None)


    def test_complex_workshop_drawing_measurement_and_preview(self) -> None:
        """Exercise mixed laser geometry, layers, units, and transformed blocks."""
        import ezdxf
        from lasercalc_engine.dxf.metadata import inspect_dxf
        from lasercalc_engine.dxf.measure import measure_modelspace_paths
        from lasercalc_engine.dxf.operations import classify_layer_operations
        from lasercalc_engine.dxf.time_estimation import (
            VectorMachineProfile,
            estimate_vector_job_time,
        )

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "synthetic-workshop-sample.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4  # millimeters, as explicitly authored
            for layer, color in (
                ("CUT", 1), ("PROFILE", 1), ("CIRCLE", 3),
                ("CURVE", 3), ("SPLINE", 3), ("BLOCK", 1), ("NOT_CUT", 7),
            ):
                doc.layers.new(layer, dxfattribs={"color": color})
            msp = doc.modelspace()

            # A 3-4-5 calibration segment and a closed 10 x 10 mm profile.
            msp.add_line((0, 0), (3, 4), dxfattribs={"layer": "CUT"})
            msp.add_lwpolyline(
                [(0, 10), (10, 10), (10, 20), (0, 20)],
                close=True,
                dxfattribs={"layer": "PROFILE"},
            )
            msp.add_circle((30, 10), 2, dxfattribs={"layer": "CIRCLE"})
            msp.add_arc((45, 10), 3, 0, 90, dxfattribs={"layer": "CURVE"})
            msp.add_ellipse(
                center=(60, 10),
                major_axis=(5, 0, 0),
                ratio=0.5,
                dxfattribs={"layer": "CURVE"},
            )
            msp.add_spline(
                fit_points=[(75, 0), (80, 8), (85, 0)],
                dxfattribs={"layer": "SPLINE"},
            )
            block = doc.blocks.new("LASER_PART")
            block.add_line((0, 0), (4, 0), dxfattribs={"layer": "0"})
            msp.add_blockref(
                "LASER_PART",
                (95, 10),
                dxfattribs={"layer": "BLOCK", "xscale": 2, "yscale": 2},
            )
            msp.add_text("ANNOTATION ONLY", dxfattribs={"layer": "NOT_CUT"})
            doc.saveas(path)

            metadata = inspect_dxf(path)
            preview = build_dxf_preview(path, tolerance=0.1)
            report = measure_modelspace_paths(path, spline_tolerance=0.01)
            operations = classify_layer_operations(
                report,
                {
                    "CUT": "cut",
                    "PROFILE": "cut",
                    "BLOCK": "cut",
                    "CIRCLE": "vector_engrave",
                    "CURVE": "vector_engrave",
                    "SPLINE": "vector_engrave",
                    "NOT_CUT": "ignore",
                },
            )
            time_report = estimate_vector_job_time(
                operations,
                VectorMachineProfile(
                    operation_speeds_mm_per_min={"cut": 1200, "vector_engrave": 3000},
                    acceleration_mm_per_s2=500,
                    pierce_delay_seconds={"cut": 0.2},
                    path_start_overhead_seconds=0.05,
                ),
            )

        self.assertEqual(metadata.unit.name, "mm")
        self.assertEqual(metadata.modelspace_entity_count, 8)
        self.assertEqual(metadata.layer_count, 9)
        self.assertEqual(preview["unit"]["name"], "mm")
        self.assertGreaterEqual(preview["path_count"], 7)
        preview_types = {item["entity_type"] for item in preview["paths"]}
        self.assertTrue({"LINE", "LWPOLYLINE", "CIRCLE", "ARC", "ELLIPSE", "SPLINE"}.issubset(preview_types))
        self.assertTrue(any(item["layer"] == "BLOCK" for item in preview["paths"]))
        self.assertTrue(all(
            math.isfinite(value)
            for item in preview["paths"]
            for point in item["points"]
            for value in point
        ))

        measured = {
            item.entity_type: item
            for item in report.measurements
            if item.length_mm is not None
        }
        self.assertTrue({"LINE", "LWPOLYLINE", "CIRCLE", "ARC", "ELLIPSE", "SPLINE"}.issubset(measured))
        cut_lines = [
            item for item in report.measurements
            if item.entity_type == "LINE" and item.layer == "CUT" and item.length_mm is not None
        ]
        self.assertEqual(len(cut_lines), 1)
        self.assertAlmostEqual(cut_lines[0].length_mm, 5.0, places=6)
        self.assertAlmostEqual(measured["CIRCLE"].length_mm, 4 * math.pi, places=6)
        self.assertAlmostEqual(measured["ARC"].length_mm, 1.5 * math.pi, places=6)
        block_measurements = [
            item for item in report.measurements
            if item.layer == "BLOCK" and item.length_mm is not None
        ]
        self.assertEqual(len(block_measurements), 1)
        self.assertAlmostEqual(block_measurements[0].length_mm, 8.0, places=6)
        self.assertGreater(report.total_length_mm, 0.0)
        self.assertTrue(math.isfinite(report.total_length_mm))

        # The known exact geometries provide independent sanity checks.
        self.assertAlmostEqual(report.total_length_mm, report.total_length_drawing_units, places=9)
        cut_lengths = [item.length_mm for item in operations.paths if item.operation == "cut"]
        self.assertAlmostEqual(sum(cut_lengths), 5.0 + 40.0 + 8.0, places=6)
        self.assertEqual(operations.unassigned_layers, ())
        self.assertGreater(time_report.estimated_paths, 0)
        self.assertGreater(time_report.total_estimated_seconds, 0.0)
        self.assertTrue(math.isfinite(time_report.total_estimated_seconds))
        self.assertTrue(any("Simplified estimate" in warning for warning in time_report.warnings))


    def test_analysis_pipeline_never_modifies_source_dxf(self) -> None:
        """Metadata, preview, and measurement must remain strictly read-only."""
        from lasercalc_engine.dxf.metadata import inspect_dxf
        from lasercalc_engine.dxf.measure import measure_modelspace_paths

        with tempfile.TemporaryDirectory() as tmp:
            path = self._drawing(tmp)
            original_bytes = path.read_bytes()
            original_digest = hashlib.sha256(original_bytes).hexdigest()

            metadata = inspect_dxf(path)
            preview = build_dxf_preview(path)
            report = measure_modelspace_paths(path)

            final_bytes = path.read_bytes()
            final_digest = hashlib.sha256(final_bytes).hexdigest()

        self.assertEqual(metadata.modelspace_entity_count, 5)
        self.assertGreater(preview["path_count"], 0)
        self.assertGreater(report.measured_path_count, 0)
        self.assertEqual(final_digest, original_digest)
        self.assertEqual(final_bytes, original_bytes)


if __name__ == "__main__":
    unittest.main()
