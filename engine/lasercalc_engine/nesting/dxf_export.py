"""Deterministic per-sheet DXF export and re-import verification for Nesting V3.

The exporter writes validated CUT contours and explicitly mapped operation paths.
It preserves source layer names/colors or uses explicit standardized mappings.
Every output is reopened and checked for operation identity and open/closed state.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Mapping, Any, Sequence

import ezdxf

from lasercalc_engine.nesting.placement_engine import NestingResult, SheetLayout
from lasercalc_engine.nesting.placement_geometry import PlacedPartGeometry
from lasercalc_engine.nesting.geometry import Point2D


class DxfExportError(ValueError):
    """Raised when a nesting result cannot be safely exported or verified."""


class DxfExportCancelledError(DxfExportError):
    """Raised when export is cooperatively cancelled between sheet files."""


@dataclass(frozen=True, slots=True)
class ExportedSheet:
    sheet_index: int
    file_name: str
    entity_count: int
    verified: bool


@dataclass(frozen=True, slots=True)
class DxfExportReport:
    output_directory: str
    manifest_file: str
    sheets: tuple[ExportedSheet, ...]
    total_entities: int


def _safe_stem(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DxfExportError("job_name must be a non-empty string")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", value.strip()).strip("_-")
    if not stem:
        raise DxfExportError("job_name does not contain any safe filename characters")
    return stem[:80]


def _validate_layer_name(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 255:
        raise DxfExportError("DXF layer names must be non-empty strings of at most 255 characters")
    if any(ord(char) < 32 for char in value):
        raise DxfExportError("DXF layer names cannot contain control characters")
    return value


def _validate_standard_mapping(mapping: Mapping[str, Any] | None) -> dict[str, tuple[str, int]]:
    if not isinstance(mapping, Mapping):
        raise DxfExportError("standardized export requires explicit operation layer mappings")
    result: dict[str, tuple[str, int]] = {}
    for operation in ("cut", "vector_engrave", "score"):
        item = mapping.get(operation)
        if item is None:
            continue
        if not isinstance(item, Mapping):
            raise DxfExportError(f"standardized {operation} mapping must be an object")
        layer = _validate_layer_name(item.get("layer"))
        color = item.get("color_index")
        if isinstance(color, bool) or not isinstance(color, int) or not 1 <= color <= 255:
            raise DxfExportError(f"standardized {operation} color_index must be an integer in [1, 255]")
        result[operation.upper()] = (layer, color)
    if "CUT" not in result:
        raise DxfExportError("standardized export requires an explicit 'cut' layer mapping")
    return result


def _all_contours(placement: PlacedPartGeometry) -> tuple[tuple[Point2D, ...], ...]:
    return (placement.outer_points, *placement.internal_voids)


def _layer_and_color(contour: Any, mode: str, standard: Mapping[str, tuple[str, int]] | None, operation: str = "CUT") -> tuple[str, dict[str, Any]]:
    if mode == "standardized_layers":
        assert standard is not None
        mapped = standard.get(operation)
        if mapped is None:
            raise DxfExportError(f"standardized export is missing an explicit {operation} layer mapping")
        return mapped[0], {"color": mapped[1]}
    if mode != "preserve_source_layers_colors":
        raise DxfExportError("mode must be preserve_source_layers_colors or standardized_layers")
    layer = _validate_layer_name(getattr(contour, "source_layer", "0") or "0")
    attrs: dict[str, Any] = {}
    color = getattr(contour, "source_color_index", None)
    true_color = getattr(contour, "source_true_color", None)
    if color is not None and isinstance(color, int) and not isinstance(color, bool) and 1 <= color <= 255:
        attrs["color"] = color
    if true_color is not None and isinstance(true_color, int) and not isinstance(true_color, bool) and 0 <= true_color <= 0xFFFFFF:
        attrs["true_color"] = true_color
    return layer, attrs


def _expected_contours(sheet: SheetLayout) -> tuple[tuple[PlacedPartGeometry, Any, tuple[Point2D, ...], bool, str], ...]:
    expected = []
    for placement in sheet.placements:
        source_contours = (placement.source_part.outer, *placement.source_part.internal_voids)
        transformed_contours = _all_contours(placement)
        for source, points in zip(source_contours, transformed_contours):
            expected.append((placement, source, points, True, "CUT"))
        for operation in placement.operation_paths:
            expected.append((placement, operation, operation.points, operation.closed, operation.operation))
    return tuple(expected)


def verify_exported_sheet(
    file_path: str | Path,
    sheet: SheetLayout,
    *,
    tolerance_mm: float = 1e-6,
    mode: str = "preserve_source_layers_colors",
    standard_layer_map: Mapping[str, Any] | None = None,
) -> int:
    """Re-open an output DXF and verify units, topology, geometry, layers and colors."""
    path = Path(file_path)
    if (
        isinstance(tolerance_mm, bool)
        or not isinstance(tolerance_mm, (int, float))
        or not isfinite(float(tolerance_mm))
        or tolerance_mm <= 0
    ):
        raise DxfExportError("verification tolerance must be a positive finite number")
    if mode not in {"preserve_source_layers_colors", "standardized_layers"}:
        raise DxfExportError("Unsupported DXF verification mode")
    standard = _validate_standard_mapping(standard_layer_map) if mode == "standardized_layers" else None
    try:
        doc = ezdxf.readfile(path)
        if int(doc.header.get("$INSUNITS", 0) or 0) != 4:
            raise DxfExportError("Exported DXF must declare millimeter units ($INSUNITS=4)")
        entities = list(doc.modelspace())
        expected = _expected_contours(sheet)
        if len(entities) != len(expected):
            raise DxfExportError(
                f"Re-import entity count mismatch: expected {len(expected)}, found {len(entities)}"
            )
        all_expected_x: list[float] = []
        all_expected_y: list[float] = []
        for index, ((placement, source_contour, points, closed, operation), entity) in enumerate(zip(expected, entities)):
            if entity.dxftype() != "LWPOLYLINE" or bool(entity.closed) != closed:
                raise DxfExportError(f"Re-imported entity {index} has an unexpected entity type or open/closed state")
            expected_layer, expected_attrs = _layer_and_color(source_contour, mode, standard, operation)
            if entity.dxf.layer != expected_layer:
                raise DxfExportError(
                    f"Re-imported entity {index} layer mismatch: expected {expected_layer!r}, found {entity.dxf.layer!r}"
                )
            expected_color = expected_attrs.get("color")
            if expected_color is not None and int(entity.dxf.get("color", 256)) != expected_color:
                raise DxfExportError(f"Re-imported entity {index} color index mismatch")
            expected_true_color = expected_attrs.get("true_color")
            if expected_true_color is not None and entity.dxf.get("true_color") != expected_true_color:
                raise DxfExportError(f"Re-imported entity {index} true color mismatch")
            actual = list(entity.get_points("xy"))
            expected_points = points[:-1] if closed and points[0] == points[-1] else points
            wanted = [(point.x_mm, point.y_mm) for point in expected_points]
            if len(actual) != len(wanted):
                raise DxfExportError(f"Re-imported entity {index} vertex count mismatch")
            for vertex_index, (actual_point, expected_point) in enumerate(zip(actual, wanted)):
                if (
                    abs(float(actual_point[0]) - expected_point[0]) > tolerance_mm
                    or abs(float(actual_point[1]) - expected_point[1]) > tolerance_mm
                ):
                    raise DxfExportError(
                        f"Re-imported entity {index} vertex {vertex_index} differs from the placed geometry"
                    )
                all_expected_x.append(expected_point[0])
                all_expected_y.append(expected_point[1])
        if all_expected_x:
            actual_bounds = (
                min(float(point[0]) for entity in entities for point in entity.get_points("xy")),
                min(float(point[1]) for entity in entities for point in entity.get_points("xy")),
                max(float(point[0]) for entity in entities for point in entity.get_points("xy")),
                max(float(point[1]) for entity in entities for point in entity.get_points("xy")),
            )
            expected_bounds = (min(all_expected_x), min(all_expected_y), max(all_expected_x), max(all_expected_y))
            if any(abs(a - b) > tolerance_mm for a, b in zip(actual_bounds, expected_bounds)):
                raise DxfExportError("Re-imported sheet bounds do not match the placed geometry")
        return len(entities)
    except DxfExportError:
        raise
    except Exception as exc:
        raise DxfExportError(f"Unable to re-import and verify {path.name}: {exc}") from exc


def _publish_without_overwrite(temp_path: Path, final_path: Path) -> None:
    try:
        # Hard-link creation is atomic and fails if the destination already exists.
        os.link(temp_path, final_path)
    except FileExistsError as exc:
        raise DxfExportError(f"Refusing to overwrite existing export: {final_path.name}") from exc
    except OSError as exc:
        raise DxfExportError(f"Unable to safely publish export {final_path.name}: {exc}") from exc
    finally:
        temp_path.unlink(missing_ok=True)


def export_nesting_result(
    result: NestingResult,
    output_directory: str | Path,
    *,
    job_name: str,
    mode: str = "preserve_source_layers_colors",
    standard_layer_map: Mapping[str, Any] | None = None,
    cancel_check: Any | None = None,
    ignored_source_entities: Sequence[Mapping[str, Any]] = (),
) -> DxfExportReport:
    """Export one verified DXF per sheet plus a deterministic source manifest.

    Partial layouts are rejected. Output names are deterministic and existing
    files are never overwritten. The original imported DXFs are never opened
    for writing.
    """
    if not isinstance(result, NestingResult):
        raise DxfExportError("result must be a NestingResult")
    if not result.complete or not result.sheets:
        raise DxfExportError("Only complete, independently validated nesting results can be exported")
    if mode not in {"preserve_source_layers_colors", "standardized_layers"}:
        raise DxfExportError("Unsupported DXF export mode")
    standard = _validate_standard_mapping(standard_layer_map) if mode == "standardized_layers" else None
    stem = _safe_stem(job_name)
    out_dir = Path(output_directory).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not out_dir.is_dir():
        raise DxfExportError("output_directory must be a directory")

    sheet_records: list[ExportedSheet] = []
    manifest_sheets: list[dict[str, Any]] = []
    published: list[Path] = []
    manifest_name = f"{stem}_manifest.json"
    manifest_path = out_dir / manifest_name
    targets = [out_dir / f"{stem}_sheet_{sheet.sheet_index + 1:03d}.dxf" for sheet in result.sheets]
    if manifest_path.exists() or any(path.exists() for path in targets):
        raise DxfExportError("One or more deterministic export filenames already exist; choose a new job name")

    try:
        for sheet, target in zip(result.sheets, targets):
            if cancel_check is not None and cancel_check():
                raise DxfExportCancelledError("DXF export cancelled before writing the next sheet")
            doc = ezdxf.new("R2010")
            doc.header["$INSUNITS"] = 4
            manifest_parts: list[dict[str, Any]] = []
            entity_count = 0
            for placement_index, placement in enumerate(sheet.placements):
                part = placement.source_part
                contours = (part.outer, *part.internal_voids)
                transformed = _all_contours(placement)
                for source_contour, points in zip(contours, transformed):
                    layer, color_attrs = _layer_and_color(source_contour, mode, standard, "CUT")
                    if layer not in doc.layers:
                        doc.layers.new(layer, dxfattribs={"color": color_attrs.get("color", 7)})
                    doc.modelspace().add_lwpolyline(
                        [(point.x_mm, point.y_mm) for point in points[:-1]],
                        close=True,
                        dxfattribs={"layer": layer, **color_attrs},
                    )
                    entity_count += 1
                for operation in placement.operation_paths:
                    layer, color_attrs = _layer_and_color(operation, mode, standard, operation.operation)
                    if layer not in doc.layers:
                        doc.layers.new(layer, dxfattribs={"color": color_attrs.get("color", 7)})
                    operation_points = operation.points[:-1] if operation.closed and operation.points[0] == operation.points[-1] else operation.points
                    doc.modelspace().add_lwpolyline(
                        [(point.x_mm, point.y_mm) for point in operation_points],
                        close=operation.closed,
                        dxfattribs={"layer": layer, **color_attrs},
                    )
                    entity_count += 1
                manifest_parts.append({
                    "placement_index": placement_index,
                    "source_file_name": getattr(part.outer, "source_file_name", None),
                    "source_index": getattr(part.outer, "source_index", None),
                    "source_entity_handle": part.outer.source_handle,
                    "source_layer": part.outer.source_layer,
                    "instance_path": list(part.outer.instance_path),
                    "rotation_degrees": placement.rotation_degrees,
                    "offset_x_mm": placement.offset_x_mm,
                    "offset_y_mm": placement.offset_y_mm,
                    "contour_count": len(contours),
                    "operation_path_count": len(placement.operation_paths),
                    "operations": [
                        {"operation": operation.operation, "source_entity_handle": operation.source_handle,
                         "source_layer": operation.source_layer, "closed": operation.closed,
                         "vertex_count": len(operation.points)}
                        for operation in placement.operation_paths
                    ],
                    "contours": [
                        {
                            "source_entity_handle": contour.source_handle,
                            "source_layer": contour.source_layer,
                            "source_color_index": contour.source_color_index,
                            "source_true_color": contour.source_true_color,
                        }
                        for contour in contours
                    ],
                })

            with tempfile.NamedTemporaryFile(prefix=f".{stem}_", suffix=".dxf", dir=out_dir, delete=False) as handle:
                temp_path = Path(handle.name)
            try:
                doc.saveas(temp_path)
                verified_count = verify_exported_sheet(
                    temp_path,
                    sheet,
                    mode=mode,
                    standard_layer_map=standard_layer_map,
                )
                if verified_count != entity_count:
                    raise DxfExportError("Verified entity count differs from exported entity count")
                _publish_without_overwrite(temp_path, target)
            finally:
                temp_path.unlink(missing_ok=True)
            published.append(target)
            sheet_records.append(ExportedSheet(sheet.sheet_index, target.name, entity_count, True))
            manifest_sheets.append({
                "sheet_index": sheet.sheet_index,
                "file_name": target.name,
                "entity_count": entity_count,
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "parts": manifest_parts,
            })

        if cancel_check is not None and cancel_check():
            raise DxfExportCancelledError("DXF export cancelled before writing the manifest")
        manifest = {
            "manifest_version": "nesting-export-v1",
            "job_name": stem,
            "units": "mm",
            "export_mode": mode,
            "ignored_source_entities": [dict(item) for item in ignored_source_entities],
            "sheet_count": len(sheet_records),
            "sheets": manifest_sheets,
        }
        encoded = json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
        with tempfile.NamedTemporaryFile(prefix=f".{stem}_manifest_", suffix=".json", dir=out_dir, delete=False) as handle:
            handle.write(encoded)
            temp_manifest = Path(handle.name)
        try:
            _publish_without_overwrite(temp_manifest, manifest_path)
        finally:
            temp_manifest.unlink(missing_ok=True)
        published.append(manifest_path)
    except Exception:
        for path in published:
            path.unlink(missing_ok=True)
        raise

    return DxfExportReport(
        output_directory=str(out_dir),
        manifest_file=manifest_name,
        sheets=tuple(sheet_records),
        total_entities=sum(item.entity_count for item in sheet_records),
    )
