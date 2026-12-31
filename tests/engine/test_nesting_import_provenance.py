"""DXF import provenance tests for effective source layer colors."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

import ezdxf
from lasercalc_engine.nesting import import_dxf_geometry, group_closed_contours


class NestingImportProvenanceTests(unittest.TestCase):
    def test_bylayer_color_is_resolved_and_retained_through_grouping(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "layer-color.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.layers.new("CUT_PROFILE", dxfattribs={"color": 3})
            doc.modelspace().add_lwpolyline(
                [(0, 0), (20, 0), (20, 10), (0, 10)],
                close=True,
                dxfattribs={"layer": "CUT_PROFILE", "color": 256},
            )
            doc.saveas(source)

            report = import_dxf_geometry(source, tolerance_mm=0.05)
            self.assertTrue(report.ready_for_nesting)
            self.assertEqual(len(report.paths), 1)
            self.assertEqual(report.paths[0].color_index, 3)
            self.assertEqual(report.paths[0].source_file_name, "layer-color.dxf")

            grouped = group_closed_contours(report.paths, {"CUT_PROFILE": "CUT"})
            self.assertTrue(grouped.ready)
            self.assertEqual(grouped.parts[0].outer.source_layer, "CUT_PROFILE")
            self.assertEqual(grouped.parts[0].outer.source_color_index, 3)
            self.assertEqual(grouped.parts[0].outer.source_file_name, "layer-color.dxf")


if __name__ == "__main__":
    unittest.main()
