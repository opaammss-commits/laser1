"""Provenance-aware grouping of normalized closed DXF contours.

Only rings from the same expanded block instance may be interpreted as an
outer contour and its internal voids. Nested rings from unrelated source
entities are reported as ambiguous instead of guessing that one is a hole.
Internal voids are retained for collision checks and are never placement areas.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Sequence

from shapely.geometry import Polygon

from lasercalc_engine.nesting.dxf_import import ImportedGeometryPath
from lasercalc_engine.nesting.topology import (
    GeometryTopologyError,
    ValidatedContour,
    validate_closed_contour,
)


@dataclass(frozen=True, slots=True)
class PartGeometry:
    """One independent part outline and its non-placeable internal void rings."""

    outer: ValidatedContour
    internal_voids: tuple[ValidatedContour, ...]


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

    @property
    def ready(self) -> bool:
        return bool(self.parts) and not self.diagnostics


def _instance_key(item: ImportedGeometryPath) -> tuple[int, tuple[str, ...]] | None:
    # A top-level modelspace entity has no shared INSERT provenance. Its handle
    # alone cannot prove that another nested contour belongs to the same part.
    if not item.instance_path:
        return None
    return item.source_index, item.instance_path


def _polygon(contour: ValidatedContour) -> Polygon:
    return Polygon([(point.x_mm, point.y_mm) for point in contour.points])


def group_closed_contours(
    imported_paths: Sequence[ImportedGeometryPath],
) -> ContourGroupingResult:
    """Group closed contours without guessing across unrelated source entities.

    Disjoint closed contours become independent parts. A contained contour is
    treated as a void only when both rings came from the same expanded INSERT
    instance. Otherwise the relationship is ambiguous and blocks readiness.
    More than one containment level is also rejected rather than assigning
    unsupported island semantics. No void geometry is exposed as a placement
    region.
    """
    contours: list[tuple[ImportedGeometryPath, ValidatedContour, Polygon]] = []
    diagnostics: list[ContourGroupingDiagnostic] = []

    for item in imported_paths:
        if not item.path.closed:
            diagnostics.append(ContourGroupingDiagnostic(
                item.source_handle, None, "open_path",
                "Open paths are not closed part boundaries; classify them separately before grouping.",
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
            contours.append((item, contour, _polygon(contour)))
        except GeometryTopologyError as exc:
            diagnostics.append(ContourGroupingDiagnostic(
                item.source_handle, None, "invalid_contour", str(exc),
            ))

    parents: dict[int, int] = {}

    # Diagnose pairwise duplicate, touching, or crossing boundaries regardless
    # of relative area. In particular, equal-area overlapping contours must not
    # escape validation merely because neither can be the other's parent.
    for left_index, (left_item, _left_contour, left_polygon) in enumerate(contours):
        for right_index in range(left_index + 1, len(contours)):
            right_item, _right_contour, right_polygon = contours[right_index]
            if left_polygon.equals(right_polygon):
                diagnostics.append(ContourGroupingDiagnostic(
                    right_item.source_handle, left_item.source_handle,
                    "duplicate_contour",
                    "Duplicate closed contours describe the same boundary and must be resolved before nesting.",
                ))
            elif (
                left_polygon.intersects(right_polygon)
                and not left_polygon.contains(right_polygon)
                and not right_polygon.contains(left_polygon)
            ):
                diagnostics.append(ContourGroupingDiagnostic(
                    right_item.source_handle, left_item.source_handle,
                    "touching_or_overlapping_contours",
                    "Contours touch or overlap without a strict containment relationship; their part relationship is ambiguous.",
                ))

    # A parent is strictly larger and fully contains the child. Geometric
    # overlap diagnostics are handled separately above.
    for child_index, (_child_item, _child, child_polygon) in enumerate(contours):
        containers: list[tuple[float, int]] = []
        for parent_index, (_parent_item, parent_contour, parent_polygon) in enumerate(contours):
            if parent_index == child_index:
                continue
            if parent_contour.area_mm2 > child_polygon.area and parent_polygon.contains(child_polygon):
                containers.append((parent_contour.area_mm2, parent_index))
        if containers:
            containers.sort()
            parents[child_index] = containers[0][1]

    # A nested relationship is safe only when provenance proves a shared
    # expanded block instance. Do not infer holes from mere geometric nesting.
    for child_index, parent_index in parents.items():
        child_item = contours[child_index][0]
        parent_item = contours[parent_index][0]
        if _instance_key(child_item) is None or _instance_key(child_item) != _instance_key(parent_item):
            diagnostics.append(ContourGroupingDiagnostic(
                child_item.source_handle, parent_item.source_handle,
                "ambiguous_nested_contours",
                "Nested contours come from unrelated source entities; explicitly group them in one DXF block instance to declare a void.",
            ))

    # Only depth 0 outlines and their immediate depth 1 voids are supported in
    # this phase. Deeper islands need a separate, explicit material topology.
    depths: dict[int, int] = {}
    for index in range(len(contours)):
        seen: set[int] = set()
        current = index
        depth = 0
        while current in parents:
            if current in seen:
                diagnostics.append(ContourGroupingDiagnostic(
                    contours[index][0].source_handle, None, "containment_cycle",
                    "Contour containment cycle detected.",
                ))
                break
            seen.add(current)
            current = parents[current]
            depth += 1
        depths[index] = depth
        if depth > 1:
            diagnostics.append(ContourGroupingDiagnostic(
                contours[index][0].source_handle, contours[current][0].source_handle,
                "nested_island_unsupported",
                "Nested islands beyond one internal-void level are not supported in this phase.",
            ))

    parts: list[PartGeometry] = []
    for index, (_item, contour, _shape) in enumerate(contours):
        if index in parents or depths.get(index, 0) != 0:
            continue
        voids = tuple(
            contours[child_index][1]
            for child_index, parent_index in parents.items()
            if parent_index == index and depths.get(child_index) == 1
            and _instance_key(contours[child_index][0]) is not None
            and _instance_key(contours[child_index][0]) == _instance_key(contours[index][0])
        )
        parts.append(PartGeometry(outer=contour, internal_voids=voids))

    return ContourGroupingResult(tuple(parts), tuple(diagnostics))
