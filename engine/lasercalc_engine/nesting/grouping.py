"""Provenance-aware grouping of DXF cut contours and associated operations."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Sequence

from shapely.geometry import LineString, Polygon

from lasercalc_engine.nesting.dxf_import import ImportedGeometryPath
from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.topology import (
    GeometryTopologyError,
    ValidatedContour,
    validate_closed_contour,
)

SUPPORTED_OPERATIONS = {"CUT", "VECTOR_ENGRAVE", "SCORE", "IGNORE"}


@dataclass(frozen=True, slots=True)
class PartOperationPath:
    """A non-cut operation path retained with the part through every transform."""
    operation: str
    points: tuple[Point2D, ...]
    closed: bool
    source_handle: str | None
    source_layer: str
    source_color_index: int | None = None
    source_true_color: int | None = None
    source_index: int | None = None
    source_file_name: str | None = None
    instance_path: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class IgnoredSourcePath:
    """An entity explicitly excluded by the operator, retained in provenance."""
    source_handle: str | None
    source_layer: str
    source_index: int
    entity_type: str
    source_file_name: str | None = None


@dataclass(frozen=True, slots=True)
class PartGeometry:
    """One independent cut outline, internal voids, and its associated operations."""
    outer: ValidatedContour
    internal_voids: tuple[ValidatedContour, ...]
    operation_paths: tuple[PartOperationPath, ...] = ()


@dataclass(frozen=True, slots=True)
class ContourGroupingDiagnostic:
    source_handle: str | None
    related_handle: str | None
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class ContourGroupingResult:
    parts: tuple[PartGeometry, ...]
    diagnostics: tuple[ContourGroupingDiagnostic, ...]
    ignored_paths: tuple[IgnoredSourcePath, ...] = ()

    @property
    def ready(self) -> bool:
        return bool(self.parts) and not self.diagnostics


def _instance_key(item: ImportedGeometryPath) -> tuple[int, tuple[str, ...]] | None:
    if not item.instance_path:
        return None
    return item.source_index, item.instance_path


def _polygon(contour: ValidatedContour) -> Polygon:
    return Polygon([(point.x_mm, point.y_mm) for point in contour.points])


def _operation_shape(item: ImportedGeometryPath):
    coords = [(point.x_mm, point.y_mm) for point in item.path.points]
    return Polygon(coords) if item.path.closed else LineString(coords)


def group_closed_contours(
    imported_paths: Sequence[ImportedGeometryPath],
    layer_mapping: dict[str, str] | None = None,
) -> ContourGroupingResult:
    """Group explicit CUT boundaries and associate explicitly mapped operations.

    Every encountered source layer must be mapped to CUT, VECTOR_ENGRAVE,
    SCORE, or IGNORE. No layer-name or color inference is performed. Open
    operation paths are retained; open CUT paths are rejected. Engrave/score
    geometry must be fully contained by exactly one cut-part envelope.
    """
    diagnostics: list[ContourGroupingDiagnostic] = []
    ignored: list[IgnoredSourcePath] = []
    cut_contours: list[tuple[ImportedGeometryPath, ValidatedContour, Polygon]] = []
    operations: list[tuple[ImportedGeometryPath, str]] = []

    if not isinstance(layer_mapping, dict):
        layer_mapping = {}

    for item in imported_paths:
        operation = layer_mapping.get(item.layer)
        if operation not in SUPPORTED_OPERATIONS:
            diagnostics.append(ContourGroupingDiagnostic(
                item.source_handle, None, "unmapped_layer",
                f"Layer {item.layer!r} has no explicit valid operation mapping. Map it to CUT, VECTOR_ENGRAVE, SCORE, or IGNORE.",
            ))
            continue
        if operation == "IGNORE":
            ignored.append(IgnoredSourcePath(
                source_handle=item.source_handle,
                source_layer=item.layer,
                source_index=item.source_index,
                entity_type=item.path.entity_type,
                source_file_name=item.source_file_name,
            ))
            continue
        if operation in {"VECTOR_ENGRAVE", "SCORE"}:
            operations.append((item, operation))
            continue
        if not item.path.closed:
            diagnostics.append(ContourGroupingDiagnostic(
                item.source_handle, None, "open_cut_path",
                "A CUT operation must be a closed contour. Map open geometry to VECTOR_ENGRAVE or SCORE if appropriate.",
            ))
            continue
        try:
            contour = validate_closed_contour(item.path)
            contour = replace(
                contour,
                source_layer=item.layer or "0",
                source_color_index=item.color_index,
                source_true_color=item.true_color,
                source_index=item.source_index,
                source_file_name=item.source_file_name,
                instance_path=item.instance_path,
            )
            cut_contours.append((item, contour, _polygon(contour)))
        except GeometryTopologyError as exc:
            diagnostics.append(ContourGroupingDiagnostic(
                item.source_handle, None, "invalid_contour", str(exc),
            ))

    parents: dict[int, int] = {}
    for left_index, (left_item, _left_contour, left_polygon) in enumerate(cut_contours):
        for right_index in range(left_index + 1, len(cut_contours)):
            right_item, _right_contour, right_polygon = cut_contours[right_index]
            if left_polygon.equals(right_polygon):
                diagnostics.append(ContourGroupingDiagnostic(
                    right_item.source_handle, left_item.source_handle,
                    "duplicate_contour",
                    "Duplicate CUT contours describe the same boundary and must be resolved before nesting.",
                ))
            elif (
                left_polygon.intersects(right_polygon)
                and not left_polygon.contains(right_polygon)
                and not right_polygon.contains(left_polygon)
            ):
                diagnostics.append(ContourGroupingDiagnostic(
                    right_item.source_handle, left_item.source_handle,
                    "touching_or_overlapping_contours",
                    "CUT contours touch or overlap without a strict containment relationship.",
                ))

    for child_index, (_child_item, _child, child_polygon) in enumerate(cut_contours):
        containers: list[tuple[float, int]] = []
        for parent_index, (_parent_item, parent_contour, parent_polygon) in enumerate(cut_contours):
            if parent_index == child_index:
                continue
            if parent_contour.area_mm2 > child_polygon.area and parent_polygon.contains(child_polygon):
                containers.append((parent_contour.area_mm2, parent_index))
        if containers:
            containers.sort()
            parents[child_index] = containers[0][1]

    for child_index, parent_index in parents.items():
        child_item = cut_contours[child_index][0]
        parent_item = cut_contours[parent_index][0]
        if _instance_key(child_item) is None or _instance_key(child_item) != _instance_key(parent_item):
            diagnostics.append(ContourGroupingDiagnostic(
                child_item.source_handle, parent_item.source_handle,
                "ambiguous_nested_contours",
                "Nested CUT contours come from unrelated source entities; explicitly group them in one DXF block instance to declare a void.",
            ))

    depths: dict[int, int] = {}
    for index in range(len(cut_contours)):
        seen: set[int] = set()
        current = index
        depth = 0
        while current in parents:
            if current in seen:
                diagnostics.append(ContourGroupingDiagnostic(
                    cut_contours[index][0].source_handle, None, "containment_cycle",
                    "CUT contour containment cycle detected.",
                ))
                break
            seen.add(current)
            current = parents[current]
            depth += 1
        depths[index] = depth
        if depth > 1:
            diagnostics.append(ContourGroupingDiagnostic(
                cut_contours[index][0].source_handle, cut_contours[current][0].source_handle,
                "nested_island_unsupported",
                "Nested islands beyond one internal-void level are not supported.",
            ))

    part_specs: list[tuple[ValidatedContour, tuple[ValidatedContour, ...], Polygon]] = []
    for index, (_item, contour, shape) in enumerate(cut_contours):
        if index in parents or depths.get(index, 0) != 0:
            continue
        voids = tuple(
            cut_contours[child_index][1]
            for child_index, parent_index in parents.items()
            if parent_index == index and depths.get(child_index) == 1
            and _instance_key(cut_contours[child_index][0]) is not None
            and _instance_key(cut_contours[child_index][0]) == _instance_key(cut_contours[index][0])
        )
        part_specs.append((contour, voids, shape))

    attached: list[list[PartOperationPath]] = [[] for _ in part_specs]
    for item, operation in operations:
        try:
            shape = _operation_shape(item)
        except Exception as exc:
            diagnostics.append(ContourGroupingDiagnostic(
                item.source_handle, None, "invalid_operation_path",
                f"Unable to validate {operation} path: {exc}",
            ))
            continue
        owners = [
            index for index, (_outer, _voids, part_shape) in enumerate(part_specs)
            if part_shape.covers(shape)
        ]
        if len(owners) != 1:
            diagnostics.append(ContourGroupingDiagnostic(
                item.source_handle, None, "unassociated_operation_path",
                f"{operation} path must be fully contained by exactly one CUT part; found {len(owners)} possible owners.",
            ))
            continue
        attached[owners[0]].append(PartOperationPath(
            operation=operation,
            points=item.path.points,
            closed=item.path.closed,
            source_handle=item.source_handle,
            source_layer=item.layer,
            source_color_index=item.color_index,
            source_true_color=item.true_color,
            source_index=item.source_index,
            source_file_name=item.source_file_name,
            instance_path=item.instance_path,
        ))

    parts = tuple(
        PartGeometry(outer=outer, internal_voids=voids, operation_paths=tuple(attached[index]))
        for index, (outer, voids, _shape) in enumerate(part_specs)
    )
    return ContourGroupingResult(parts, tuple(diagnostics), tuple(ignored))
