"""Tests for read-only Modelspace entity inventory."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.dxf.entities import inspect_modelspace_entities  # noqa: E402
from lasercalc_engine.dxf.metadata import DxfImportError  # noqa: E402


class DxfEntityInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import ezdxf  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("ezdxf geometry extra is not installed")

    def test_inventory_counts_modelspace_and_preserves_source_identity(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inventory.dxf"
            doc = ezdxf.new("R2013")
            doc.layers.new("CUT", dxfattribs={"color": 1})
            doc.layers.new("ENGRAVE", dxfattribs={"color": 3})
            msp = doc.modelspace()
            line = msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "CUT"})
            msp.add_circle((20, 20), 5, dxfattribs={"layer": "ENGRAVE"})

            block = doc.blocks.new("PART")
            block.add_line((0, 0), (2, 0), dxfattribs={"layer": "CUT"})
            msp.add_blockref("PART", (40, 40), dxfattribs={"layer": "CUT"})
            doc.saveas(path)

            inventory = inspect_modelspace_entities(path)
            self.assertEqual(inventory.modelspace_entity_count, 3)
            self.assertEqual(inventory.insert_count, 1)
            self.assertEqual(
                inventory.entity_type_counts,
                (("CIRCLE", 1), ("INSERT", 1), ("LINE", 1)),
            )
            self.assertEqual(
                inventory.layer_entity_counts,
                (("CUT", 2), ("ENGRAVE", 1)),
            )
            self.assertEqual(inventory.records[0].handle, line.dxf.handle)
            self.assertEqual(inventory.records[0].source_index, 0)
            self.assertEqual(inventory.records[0].coordinate_system, "WCS")
            self.assertEqual(
                inventory.records[0].geometry["start"],
                (0.0, 0.0, 0.0),
            )
            self.assertEqual(
                inventory.records[1].geometry["radius"],
                5.0,
            )
            self.assertEqual(inventory.records[2].entity_type, "INSERT")
            self.assertEqual(
                inventory.records[2].geometry["block_name"],
                "PART",
            )
            self.assertTrue(inventory.warnings)
            # The block's child LINE is not double-counted in this stage.

    def test_normalizes_arc_and_bulge_polyline_in_source_coordinates(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "curves.dxf"
            doc = ezdxf.new("R2013")
            msp = doc.modelspace()
            msp.add_arc((5, 5), 2, 30, 120)
            msp.add_lwpolyline(
                [(0, 0, 1.0), (10, 0, 0.0)],
                format="xyb",
            )
            doc.saveas(path)

            inventory = inspect_modelspace_entities(path)
            arc, polyline = inventory.records
            self.assertEqual(arc.entity_type, "ARC")
            self.assertEqual(arc.coordinate_system, "OCS")
            self.assertEqual(arc.geometry["radius"], 2.0)
            self.assertEqual(arc.geometry["start_angle_degrees"], 30.0)
            self.assertEqual(arc.geometry["end_angle_degrees"], 120.0)
            self.assertEqual(polyline.entity_type, "LWPOLYLINE")
            self.assertEqual(
                polyline.geometry["vertices_xy_bulge"],
                ((0.0, 0.0, 1.0), (10.0, 0.0, 0.0)),
            )

    def test_entity_limit_is_enforced(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "too-many.dxf"
            doc = ezdxf.new()
            msp = doc.modelspace()
            msp.add_line((0, 0), (1, 0))
            msp.add_line((0, 1), (1, 1))
            doc.saveas(path)

            with self.assertRaises(DxfImportError):
                inspect_modelspace_entities(path, max_entities=1)

    def test_invalid_entity_limits_are_rejected_before_file_access(self) -> None:
        for value in (0, True, 1.5, 1_000_001):
            with self.subTest(max_entities=value):
                with self.assertRaises(ValueError):
                    inspect_modelspace_entities(
                        "not-read.dxf",
                        max_entities=value,
                    )


if __name__ == "__main__":
    unittest.main()
