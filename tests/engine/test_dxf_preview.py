"""Safety and geometry tests for bounded DXF preview payloads."""
from __future__ import annotations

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


if __name__ == "__main__":
    unittest.main()
