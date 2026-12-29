"""Tests for explicit DXF layer-to-operation assignment."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.dxf.measure import measure_modelspace_paths  # noqa: E402
from lasercalc_engine.dxf.operations import (  # noqa: E402
    OperationType,
    classify_layer_operations,
)


class DxfOperationMappingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import ezdxf  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("ezdxf geometry extra is not installed")

    def _measurement(self, root: str):
        import ezdxf

        path = Path(root) / "operations.dxf"
        doc = ezdxf.new("R2013")
        doc.header["$INSUNITS"] = 4
        doc.layers.new("CUT", dxfattribs={"color": 1})
        doc.layers.new("ENGRAVE", dxfattribs={"color": 3})
        doc.layers.new("MYSTERY", dxfattribs={"color": 5})
        msp = doc.modelspace()
        msp.add_line((0, 0), (3, 4), dxfattribs={"layer": "CUT"})
        msp.add_circle((10, 10), 2, dxfattribs={"layer": "ENGRAVE"})
        msp.add_line((20, 20), (20, 25), dxfattribs={"layer": "MYSTERY"})
        doc.saveas(path)
        return measure_modelspace_paths(path)

    def test_mapping_is_exact_and_unmapped_layers_remain_unassigned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            measured = self._measurement(tmp)
            report = classify_layer_operations(
                measured,
                {
                    "CUT": OperationType.CUT,
                    "ENGRAVE": "ignore",
                    "OLD_LAYER": "score",
                },
            )

            self.assertEqual(report.assigned_layers, ("CUT", "ENGRAVE"))
            self.assertEqual(report.unassigned_layers, ("MYSTERY",))
            self.assertEqual(len(report.by_operation), 1)
            self.assertEqual(report.by_operation[0].operation, "cut")
            self.assertEqual(report.by_operation[0].path_count, 1)
            self.assertAlmostEqual(report.by_operation[0].total_length_mm or 0.0, 5.0)
            self.assertTrue(any("MYSTERY" in warning for warning in report.warnings))
            self.assertTrue(any("OLD_LAYER" in warning for warning in report.warnings))

    def test_layer_names_and_colors_are_not_used_as_automatic_hints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            measured = self._measurement(tmp)
            report = classify_layer_operations(measured, {})
            self.assertEqual(report.unassigned_layers, ("CUT", "ENGRAVE", "MYSTERY"))
            self.assertEqual(report.by_operation, ())

    def test_invalid_operation_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            measured = self._measurement(tmp)
            with self.assertRaises(ValueError):
                classify_layer_operations(measured, {"CUT": "engrave-everything"})


if __name__ == "__main__":
    unittest.main()
