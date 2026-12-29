"""Tests for safe DXF document metadata inspection."""
from __future__ import annotations

import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.dxf.metadata import (  # noqa: E402
    DxfImportError,
    MAX_FILE_BYTES_LIMIT,
    inspect_dxf,
    resolve_insunits,
)


class DxfUnitResolutionTests(unittest.TestCase):
    def test_common_linear_units(self) -> None:
        expected = {
            1: ("in", 25.4),
            2: ("ft", 304.8),
            4: ("mm", 1.0),
            5: ("cm", 10.0),
            6: ("m", 1000.0),
            7: ("km", 1_000_000.0),
            10: ("yd", 914.4),
        }
        for code, (name, factor) in expected.items():
            with self.subTest(code=code):
                unit = resolve_insunits(code)
                self.assertTrue(unit.is_resolved)
                self.assertEqual(unit.name, name)
                self.assertAlmostEqual(unit.millimeters_per_unit or 0.0, factor)

    def test_unitless_and_unknown_are_not_guessed(self) -> None:
        for code in (0, 999):
            with self.subTest(code=code):
                unit = resolve_insunits(code)
                self.assertFalse(unit.is_resolved)
                self.assertIsNone(unit.millimeters_per_unit)


class DxfMetadataInspectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            import ezdxf  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("ezdxf geometry extra is not installed")

    def test_inspects_document_and_layers_without_operation_guessing(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.dxf"
            doc = ezdxf.new("R2013")
            doc.header["$INSUNITS"] = 4
            doc.layers.new("CUT_RED", dxfattribs={"color": 1})
            doc.modelspace().add_line((0, 0), (100, 0), dxfattribs={"layer": "CUT_RED"})
            doc.saveas(path)

            result = inspect_dxf(path)
            self.assertEqual(result.file_name, "sample.dxf")
            self.assertEqual(result.dxf_version, "AC1027")
            self.assertEqual(result.unit.name, "mm")
            self.assertEqual(result.unit.millimeters_per_unit, 1.0)
            self.assertEqual(result.modelspace_entity_count, 1)
            self.assertIsNone(result.extents_min)
            self.assertIsNone(result.extents_max)
            self.assertIn("CUT_RED", {layer.name for layer in result.layers})
            self.assertFalse(hasattr(result.layers[0], "operation"))

    def test_unitless_document_returns_warning_not_assumed_mm(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unitless.dxf"
            doc = ezdxf.new()
            doc.header["$INSUNITS"] = 0
            doc.saveas(path)

            result = inspect_dxf(path)
            self.assertFalse(result.unit.is_resolved)
            self.assertIsNone(result.unit.millimeters_per_unit)
            self.assertTrue(result.warnings)

    def test_rejects_empty_wrong_extension_and_oversized_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            empty = root / "empty.dxf"
            empty.write_bytes(b"")
            with self.assertRaises(DxfImportError):
                inspect_dxf(empty)

            wrong = root / "drawing.txt"
            wrong.write_text("not a dxf", encoding="utf-8")
            with self.assertRaises(DxfImportError):
                inspect_dxf(wrong)

            large = root / "large.dxf"
            large.write_bytes(b"12345")
            with self.assertRaises(DxfImportError):
                inspect_dxf(large, max_file_bytes=4)

    def test_metadata_entity_scan_obeys_hard_limit(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "many-entities.dxf"
            doc = ezdxf.new()
            msp = doc.modelspace()
            msp.add_line((0, 0), (1, 0))
            msp.add_line((0, 1), (1, 1))
            doc.saveas(path)
            with self.assertRaisesRegex(DxfImportError, "Modelspace entity limit"):
                inspect_dxf(path, max_entities=1)

    def test_metadata_entity_limit_rejects_invalid_configuration(self) -> None:
        for value in (0, True, 1.5, 1_000_001):
            with self.subTest(max_entities=value):
                with self.assertRaises(ValueError):
                    inspect_dxf("not-read.dxf", max_entities=value)

    def test_file_size_configuration_has_hard_typed_limit(self) -> None:
        from lasercalc_engine.dxf.metadata import _validated_path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "small.dxf"
            path.write_text("x", encoding="utf-8")
            for value in (0, True, 1.5, MAX_FILE_BYTES_LIMIT + 1):
                with self.subTest(max_file_bytes=value):
                    with self.assertRaises(ValueError):
                        _validated_path(path, value)

    def test_wraps_unexpected_parser_errors_as_import_errors(self) -> None:
        import ezdxf

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "parser-error.dxf"
            path.write_text("valid-sized-placeholder", encoding="utf-8")
            with patch.object(ezdxf, "readfile", side_effect=RuntimeError("parser failure")):
                with self.assertRaisesRegex(DxfImportError, "Unable to read DXF document"):
                    inspect_dxf(path)
            with patch.object(ezdxf, "readfile", side_effect=MemoryError("out of memory")):
                with self.assertRaises(MemoryError):
                    inspect_dxf(path)

    def test_malformed_and_truncated_dxf_fail_consistently_across_analysis_apis(self) -> None:
        from lasercalc_engine.dxf.measure import measure_modelspace_paths
        from lasercalc_engine.dxf.preview import build_dxf_preview

        malformed = b"this is not a DXF document"
        # A valid-looking HEADER followed by an incomplete LINE record and no
        # terminating section/EOF markers exercises parser truncation handling.
        truncated = (
            b"0\\nSECTION\\n2\\nHEADER\\n9\\n$ACADVER\\n1\\nAC1027\\n"
            b"0\\nENDSEC\\n0\\nSECTION\\n2\\nENTITIES\\n"
            b"0\\nLINE\\n10\\n0\\n20\\n0\\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            for name, payload in (("malformed", malformed), ("truncated", truncated)):
                with self.subTest(kind=name):
                    path = Path(tmp) / f"{name}.dxf"
                    path.write_bytes(payload)
                    original = path.read_bytes()
                    for analyze in (
                        inspect_dxf,
                        measure_modelspace_paths,
                        build_dxf_preview,
                    ):
                        with self.subTest(api=analyze.__name__):
                            with self.assertRaises(DxfImportError):
                                analyze(path)
                    self.assertEqual(path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
