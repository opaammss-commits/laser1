"""Geometric path-length measurement for supported 2D DXF entities.

Lengths are reported in source drawing units and, when units are resolved,
also in millimeters. The source drawing is never modified. INSERT/MINSERT
references are expanded virtually so their transformed geometry is measured
without rearranging or rewriting the drawing.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from math import atan, cos, hypot, isfinite, pi, sin, sqrt
from pathlib import Path
from typing import Any, Callable, Iterator

from lasercalc_engine.dxf.entities import _entity_geometry
from lasercalc_engine.dxf.metadata import (
    DEFAULT_MAX_FILE_BYTES,
    DxfImportError,
    DxfLayerMetadata,
    DxfUnit,
    MAX_LAYER_COUNT_LIMIT,
    _load_document,
    resolve_insunits,
)

DEFAULT_MAX_ENTITIES = 250_000
MAX_ENTITIES_LIMIT = 1_000_000
DEFAULT_SPLINE_TOLERANCE = 0.01
DEFAULT_MAX_BLOCK_DEPTH = 8
MAX_BLOCK_DEPTH_LIMIT = 32
MAX_SPLINE_FLATTENED_POINTS = 100_000

# These entities are known annotations or markers, not laser-cut paths.
# Other unmeasured entity types are surfaced as warnings so geometry is never
# silently omitted from a user's estimate.
NON_PATH_ENTITY_TYPES = frozenset({
    "POINT",
    "TEXT",
    "MTEXT",
    "ATTRIB",
    "ATTDEF",
    "DIMENSION",
    "LEADER",
    "MLEADER",
    "TOLERANCE",
    "ACAD_TABLE",
    "VIEWPORT",
    "IMAGE",
    "WIPEOUT",
    "UNDERLAY",
})


@dataclass(frozen=True)
class DxfPathMeasurement:
    source_index: int
    handle: str | None
    entity_type: str
    layer: str
    length_drawing_units: float | None
    length_mm: float | None
    method: str | None
    tolerance_drawing_units: float | None
    warning: str | None
    instance_path: tuple[str, ...] = ()


@dataclass(frozen=True)
class DxfLayerLength:
    layer: str
    path_count: int
    total_length_drawing_units: float
    total_length_mm: float | None


@dataclass(frozen=True)
class DxfMeasurementReport:
    file_name: str
    dxf_version: str
    unit: DxfUnit
    layers: tuple[DxfLayerMetadata, ...]
    entity_count: int
    source_entity_type_counts: tuple[tuple[str, int], ...]
    expanded_entity_count: int
    expanded_entity_type_counts: tuple[tuple[str, int], ...]
    measured_path_count: int
    total_length_drawing_units: float
    total_length_mm: float | None
    by_layer: tuple[DxfLayerLength, ...]
    measurements: tuple[DxfPathMeasurement, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _bulge_segment_length(
    start: tuple[float, float],
    end: tuple[float, float],
    bulge: float,
) -> float:
    chord = hypot(end[0] - start[0], end[1] - start[1])
    if chord == 0.0:
        return 0.0
    magnitude = abs(bulge)
    if magnitude < 1e-14:
        return chord
    return chord * (1.0 + magnitude * magnitude) * atan(magnitude) / magnitude


def _polyline_length(
    vertices: tuple[tuple[float, float, float], ...],
    closed: bool,
) -> float:
    if len(vertices) < 2:
        return 0.0
    segment_count = len(vertices) if closed else len(vertices) - 1
    total = 0.0
    for index in range(segment_count):
        current = vertices[index]
        following = vertices[(index + 1) % len(vertices)]
        total += _bulge_segment_length(
            (current[0], current[1]),
            (following[0], following[1]),
            current[2],
        )
    return total


def _adaptive_simpson(
    function: Callable[[float], float],
    start: float,
    end: float,
    tolerance: float,
    max_depth: int = 20,
) -> float:
    if end <= start:
        return 0.0

    def simpson(a: float, b: float, fa: float, fm: float, fb: float) -> float:
        return (b - a) * (fa + 4.0 * fm + fb) / 6.0

    midpoint = (start + end) / 2.0
    fa, fm, fb = function(start), function(midpoint), function(end)
    whole = simpson(start, end, fa, fm, fb)

    def recurse(
        a: float,
        b: float,
        f_a: float,
        f_m: float,
        f_b: float,
        estimate: float,
        epsilon: float,
        depth: int,
    ) -> float:
        mid = (a + b) / 2.0
        left_mid, right_mid = (a + mid) / 2.0, (mid + b) / 2.0
        f_lm, f_rm = function(left_mid), function(right_mid)
        left = simpson(a, mid, f_a, f_lm, f_m)
        right = simpson(mid, b, f_m, f_rm, f_b)
        delta = left + right - estimate
        if depth <= 0 or abs(delta) <= 15.0 * epsilon:
            return left + right + delta / 15.0
        return (
            recurse(a, mid, f_a, f_lm, f_m, left, epsilon / 2.0, depth - 1)
            + recurse(mid, b, f_m, f_rm, f_b, right, epsilon / 2.0, depth - 1)
        )

    return recurse(start, end, fa, fm, fb, whole, tolerance, max_depth)


def _ellipse_length(geometry: dict[str, Any], tolerance: float) -> float:
    major = geometry["major_axis"]
    a = sqrt(sum(component * component for component in major))
    ratio = float(geometry["ratio"])
    if a <= 0.0 or ratio <= 0.0:
        raise ValueError("Ellipse has a non-positive major axis or ratio")
    b = a * ratio
    start = float(geometry["start_parameter"])
    end = float(geometry["end_parameter"])
    while end < start:
        end += 2.0 * pi
    if end - start > 2.0 * pi + 1e-9:
        raise ValueError("Ellipse parameter interval exceeds one revolution")
    speed = lambda angle: sqrt((a * sin(angle)) ** 2 + (b * cos(angle)) ** 2)
    return _adaptive_simpson(speed, start, end, tolerance)


def _require_finite(values: Any, label: str) -> None:
    """Reject non-finite DXF coordinates and parameters before they taint totals."""
    try:
        finite = all(isfinite(float(value)) for value in values)
    except (TypeError, ValueError, OverflowError):
        finite = False
    if not finite:
        raise ValueError(f"{label} contains a non-finite or invalid numeric value")


def _planar_line_length(geometry: dict[str, Any]) -> float:
    start = geometry["start"]
    end = geometry["end"]
    _require_finite((*start, *end), "LINE coordinates")
    if abs(start[2] - end[2]) > 1e-9:
        raise ValueError("Non-planar LINE is not supported for 2D laser path totals")
    return hypot(end[0] - start[0], end[1] - start[1])


def _is_xy_planar_ocs(geometry: dict[str, Any]) -> bool:
    """Return whether an OCS entity lies in a plane parallel to world XY."""
    extrusion = geometry.get("extrusion", (0.0, 0.0, 1.0))
    x, y, z = (float(value) for value in extrusion)
    if not all(isfinite(value) for value in (x, y, z)):
        return False
    magnitude = sqrt(x * x + y * y + z * z)
    if not isfinite(magnitude) or magnitude <= 1e-12:
        return False
    x, y, z = x / magnitude, y / magnitude, z / magnitude
    return abs(x) <= 1e-9 and abs(y) <= 1e-9 and abs(abs(z) - 1.0) <= 1e-9


def _flatten_spline_points(entity: Any, tolerance: float) -> tuple[Any, ...]:
    """Flatten incrementally and stop pathological curves at a fixed point cap."""
    points: list[Any] = []
    for point in entity.flattening(distance=tolerance):
        if len(points) >= MAX_SPLINE_FLATTENED_POINTS:
            raise ValueError(
                "SPLINE flattening exceeds the safety limit "
                f"({MAX_SPLINE_FLATTENED_POINTS} points)"
            )
        points.append(point)
    return tuple(points)


def _measure_entity(
    entity: Any,
    tolerance: float,
) -> tuple[float | None, str | None, float | None, str | None]:
    kind = str(entity.dxftype()).upper()
    _coordinate_system, geometry = _entity_geometry(entity)

    if kind == "LINE" and geometry is not None:
        return _planar_line_length(geometry), "exact", None, None
    if kind == "CIRCLE" and geometry is not None:
        if not _is_xy_planar_ocs(geometry):
            return None, None, None, "Non-XY CIRCLE plane is not supported for 2D laser path totals"
        radius = float(geometry["radius"])
        _require_finite((radius,), "CIRCLE radius")
        if radius <= 0.0:
            raise ValueError("Circle radius must be positive")
        return 2.0 * pi * radius, "exact", None, None
    if kind == "ARC" and geometry is not None:
        if not _is_xy_planar_ocs(geometry):
            return None, None, None, "Non-XY ARC plane is not supported for 2D laser path totals"
        radius = float(geometry["radius"])
        start_angle = float(geometry["start_angle_degrees"])
        end_angle = float(geometry["end_angle_degrees"])
        _require_finite((radius, start_angle, end_angle), "ARC parameters")
        if radius <= 0.0:
            raise ValueError("Arc radius must be positive")
        sweep = (end_angle - start_angle) % 360.0
        return radius * sweep * pi / 180.0, "exact", None, None
    if kind == "POLYLINE" and entity.get_mode() != "AcDb2dPolyline":
        return None, None, None, "3D POLYLINE is not supported for 2D laser path totals"
    if kind in {"LWPOLYLINE", "POLYLINE"} and geometry is not None:
        if not _is_xy_planar_ocs(geometry):
            return None, None, None, f"Non-XY {kind} plane is not supported for 2D laser path totals"
        vertices = geometry["vertices_xy_bulge"]
        _require_finite(
            (value for vertex in vertices for value in vertex),
            f"{kind} vertices",
        )
        return (
            _polyline_length(
                vertices,
                bool(geometry["closed"]),
            ),
            "exact",
            None,
            None,
        )
    if kind == "ELLIPSE" and geometry is not None:
        _require_finite(
            (*geometry["center"], *geometry["major_axis"], geometry["ratio"],
             geometry["start_parameter"], geometry["end_parameter"]),
            "ELLIPSE parameters",
        )
        if not _is_xy_planar_ocs(geometry):
            return None, None, None, "Non-XY ELLIPSE plane is not supported for 2D laser path totals"
        integration_tolerance = max(tolerance * 0.0001, 1e-10)
        return (
            _ellipse_length(geometry, integration_tolerance),
            "adaptive_simpson",
            integration_tolerance,
            None,
        )
    if kind == "SPLINE":
        points = _flatten_spline_points(entity, tolerance)
        _require_finite(
            (coordinate for point in points for coordinate in (point.x, point.y, point.z)),
            "SPLINE coordinates",
        )
        if len(points) < 2:
            return 0.0, "adaptive_flattening", tolerance, None
        z_values = [float(point.z) for point in points]
        if max(z_values) - min(z_values) > 1e-9:
            return None, None, None, "Non-planar SPLINE is not supported for 2D laser path totals"
        length = sum(
            hypot(float(b.x) - float(a.x), float(b.y) - float(a.y))
            for a, b in zip(points, points[1:])
        )
        return length, "adaptive_flattening", tolerance, None
    return None, None, None, None


def _effective_dxf_color(entity: Any, *, document: Any, effective_layer: str, inherited_color: int | None = None, inherited_true_color: int | None = None) -> tuple[int | None, int | None]:
    """Resolve effective ACI/true color through BYLAYER and BYBLOCK."""
    raw = entity.dxf.get("color", 256)
    try:
        raw = int(raw) if raw is not None else 256
    except (TypeError, ValueError):
        raw = 256
    layer_color = None
    layer_true_color = None
    try:
        layer = document.layers.get(effective_layer)
        if layer is not None:
            value = int(layer.dxf.color)
            layer_color = abs(value) if value else None
            if layer.dxf.hasattr("true_color"):
                layer_true_color = int(layer.dxf.true_color)
    except (AttributeError, TypeError, ValueError):
        pass
    if raw == 0:
        color, true_color = inherited_color, inherited_true_color
    elif raw == 256:
        color, true_color = layer_color, layer_true_color
    else:
        color = abs(raw) if 1 <= abs(raw) <= 255 else layer_color
        true_color = None
    try:
        explicit_true = entity.dxf.get("true_color")
        if explicit_true is not None:
            true_color = int(explicit_true)
    except (TypeError, ValueError):
        pass
    return color, true_color

def _expand_insert(
    insert: Any,
    *,
    source_index: int,
    source_handle: str | None,
    inherited_layer: str,
    block_stack: tuple[str, ...],
    instance_path: tuple[str, ...],
    depth: int,
    max_block_depth: int,
    warnings: set[str],
    block_instance_count: list[int] | None = None,
    max_entities: int = MAX_ENTITIES_LIMIT,
    parent_matrix: Any = None,
    document: Any = None,
    include_color_context: bool = False,
    inherited_color: int | None = None,
    inherited_true_color: int | None = None,
) -> Iterator[tuple[Any, ...]]:
    """Expand blocks while composing transforms before touching leaf geometry.

    ezdxf virtual INSERT copies cannot always represent a parent non-uniform
    scale combined with a rotated nested INSERT. Compose the original INSERT
    matrices instead and transform only non-INSERT leaf entities.
    """
    from ezdxf import transform
    from ezdxf.math import Matrix44

    if block_instance_count is None:
        block_instance_count = [0]
    block_name = str(insert.dxf.name)
    if block_name in block_stack:
        warnings.add(f"Recursive block reference detected and skipped: {block_name}")
        return
    if depth >= max_block_depth:
        warnings.add(
            f"Maximum block nesting depth ({max_block_depth}) reached at {block_name}"
        )
        return

    try:
        instances = insert.multi_insert()
        for instance_index, instance in enumerate(instances):
            if int(insert.mcount) > 1:
                block_instance_count[0] += 1
                if block_instance_count[0] > max_entities:
                    raise DxfImportError(
                        "Expanded DXF exceeds the configured entity limit "
                        f"({max_entities}) while enumerating block instances"
                    )
            current_path = instance_path + (f"{block_name}[{instance_index}]",)
            insert_layer = str(instance.dxf.get("layer", "0"))
            effective_insert_layer = inherited_layer if insert_layer == "0" else insert_layer
            insert_color, insert_true_color = (
                _effective_dxf_color(instance, document=document, effective_layer=effective_insert_layer,
                    inherited_color=inherited_color, inherited_true_color=inherited_true_color)
                if document is not None else (inherited_color, inherited_true_color)
            )
            try:
                instance_matrix = instance.matrix44()
                matrix = (
                    instance_matrix
                    if parent_matrix is None
                    else Matrix44.chain(instance_matrix, parent_matrix)
                )
                block_layout = instance.block()
                if block_layout is None:
                    warnings.add(
                        f"Unable to expand block {block_name} instance "
                        f"{instance_index}: block definition is missing"
                    )
                    continue

                # Reflected LWPOLYLINE bulges are not preserved by transform.copies
                # in every ezdxf version. Use virtual expansion only for flat,
                # uniformly scaled blocks containing an LWPOLYLINE; retain matrix
                # composition for nested or anisotropically scaled blocks.
                has_nested_insert = any(child.dxftype() == "INSERT" for child in block_layout)
                has_lwpolyline = any(child.dxftype() == "LWPOLYLINE" for child in block_layout)
                x_scale = abs(float(instance.dxf.get("xscale", 1.0)))
                y_scale = abs(float(instance.dxf.get("yscale", 1.0)))
                # virtual_entities() applies only this INSERT's matrix. When a parent INSERT
                # exists, use the already-composed matrix path below instead.
                if (
                    has_lwpolyline
                    and not has_nested_insert
                    and parent_matrix is None
                    and not include_color_context
                    and abs(x_scale - y_scale) <= 1e-9
                ):
                    skipped: list[str] = []

                    def on_skipped(entity: Any, reason: str) -> None:
                        skipped.append(f"{entity.dxftype()}: {reason}")

                    try:
                        for child in instance.virtual_entities(skipped_entity_callback=on_skipped):
                            child_layer = str(child.dxf.get("layer", "0"))
                            effective_layer = inherited_layer if child_layer == "0" else child_layer
                            yield (child, source_index, source_handle, effective_layer, current_path)
                        for message in skipped:
                            warnings.add(f"Skipped block entity in {block_name}: {message}")
                        continue
                    except (DxfImportError, MemoryError):
                        raise
                    except Exception as exc:
                        warnings.add(
                            f"Unable to virtually expand reflected polyline block "
                            f"{block_name} instance {instance_index}: {type(exc).__name__}: {exc}"
                        )
                        continue

                for child in block_layout:
                    if child.dxftype() == "ATTDEF":
                        continue
                    child_layer = str(child.dxf.get("layer", "0"))
                    effective_layer = (
                        inherited_layer if child_layer == "0" else child_layer
                    )
                    if child.dxftype() == "INSERT":
                        yield from _expand_insert(
                            child,
                            source_index=source_index,
                            source_handle=source_handle,
                            inherited_layer=effective_layer,
                            block_stack=block_stack + (block_name,),
                            instance_path=current_path,
                            depth=depth + 1,
                            max_block_depth=max_block_depth,
                            warnings=warnings,
                            parent_matrix=matrix,
                            document=document,
                            include_color_context=include_color_context,
                            inherited_color=insert_color,
                            inherited_true_color=insert_true_color,
                            block_instance_count=block_instance_count,
                            max_entities=max_entities,
                        )
                        continue

                    try:
                        transform_source = child
                        if (
                            child.dxftype() == "SPLINE"
                            and not child.control_points
                            and child.fit_points
                        ):
                            # Fit-point-only SPLINEs are reconstructed from fit
                            # points when flattened. Non-uniform scaling changes
                            # their chord parameterization, so materialize the
                            # original control frame before applying the matrix.
                            transform_source = child.copy()
                            transform_source.apply_construction_tool(
                                child.construction_tool()
                            )
                        logger, transformed_entities = transform.copies(
                            [transform_source],
                            m=matrix,
                        )
                        for entry in logger:
                            warnings.add(
                                f"Skipped block entity in {block_name}: "
                                f"{child.dxftype()}: {entry.msg}"
                            )
                        for transformed in transformed_entities:
                            record = (transformed, source_index, source_handle, effective_layer, current_path)
                            if include_color_context:
                                color, true_color = _effective_dxf_color(
                                    child, document=document, effective_layer=effective_layer,
                                    inherited_color=insert_color, inherited_true_color=insert_true_color,
                                )
                                yield (*record, color, true_color)
                            else:
                                yield record
                    except (DxfImportError, MemoryError):
                        raise
                    except Exception as exc:
                        warnings.add(
                            f"Unable to transform {child.dxftype()} in block "
                            f"{block_name} instance {instance_index}: "
                            f"{type(exc).__name__}: {exc}"
                        )
            except (DxfImportError, MemoryError):
                raise
            except Exception as exc:
                warnings.add(
                    f"Unable to expand block {block_name} instance "
                    f"{instance_index}: {type(exc).__name__}: {exc}"
                )
    except (DxfImportError, MemoryError):
        raise
    except Exception as exc:
        warnings.add(
            f"Unable to enumerate block instances for {block_name}: "
            f"{type(exc).__name__}: {exc}"
        )


def _iter_modelspace_leaves(
    document: Any,
    *,
    max_entities: int,
    max_block_depth: int,
    warnings: set[str],
    include_color_context: bool = False,
) -> Iterator[tuple[Any, ...]]:
    source_count = 0
    expanded_count = 0
    block_instance_count = [0]
    for source_index, entity in enumerate(document.modelspace()):
        source_count += 1
        if source_count > max_entities:
            raise DxfImportError(
                f"DXF exceeds the configured Modelspace entity limit ({max_entities})"
            )
        handle_value = entity.dxf.get("handle")
        source_handle = str(handle_value) if handle_value is not None else None
        layer = str(entity.dxf.get("layer", "0"))
        if entity.dxftype() == "INSERT":
            leaves = _expand_insert(
                entity,
                source_index=source_index,
                source_handle=source_handle,
                inherited_layer=layer,
                block_stack=(),
                instance_path=(),
                depth=0,
                max_block_depth=max_block_depth,
                warnings=warnings,
                document=document,
                include_color_context=include_color_context,
                block_instance_count=block_instance_count,
                max_entities=max_entities,
            )
        else:
            if include_color_context:
                color, true_color = _effective_dxf_color(entity, document=document, effective_layer=layer)
                leaves = iter(((entity, source_index, source_handle, layer, (), color, true_color),))
            else:
                leaves = iter(((entity, source_index, source_handle, layer, ()),))
        for leaf in leaves:
            expanded_count += 1
            if expanded_count > max_entities:
                raise DxfImportError(
                    f"Expanded DXF exceeds the configured entity limit ({max_entities})"
                )
            yield leaf


def measure_modelspace_paths(
    file_path: str | Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_entities: int = DEFAULT_MAX_ENTITIES,
    max_block_depth: int = DEFAULT_MAX_BLOCK_DEPTH,
    spline_tolerance: float = DEFAULT_SPLINE_TOLERANCE,
    unit_override_code: int | None = None,
    include_measurements: bool = True,
) -> DxfMeasurementReport:
    """Measure supported Modelspace paths, including transformed block contents."""
    if isinstance(max_entities, bool) or not isinstance(max_entities, int):
        raise ValueError("max_entities must be an integer")
    if max_entities <= 0:
        raise ValueError("max_entities must be greater than zero")
    if max_entities > MAX_ENTITIES_LIMIT:
        raise ValueError(
            f"max_entities cannot exceed the safety limit ({MAX_ENTITIES_LIMIT})"
        )
    if isinstance(max_block_depth, bool) or not isinstance(max_block_depth, int):
        raise ValueError("max_block_depth must be an integer")
    if max_block_depth <= 0:
        raise ValueError("max_block_depth must be greater than zero")
    if max_block_depth > MAX_BLOCK_DEPTH_LIMIT:
        raise ValueError(
            f"max_block_depth cannot exceed the safety limit ({MAX_BLOCK_DEPTH_LIMIT})"
        )
    if isinstance(spline_tolerance, bool) or not isinstance(spline_tolerance, (int, float)):
        raise ValueError("spline_tolerance must be a finite number greater than zero")
    try:
        spline_tolerance = float(spline_tolerance)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(
            "spline_tolerance must be a finite number greater than zero"
        ) from exc
    if not isfinite(spline_tolerance) or spline_tolerance <= 0.0:
        raise ValueError("spline_tolerance must be a finite number greater than zero")
    if not isinstance(include_measurements, bool):
        raise ValueError("include_measurements must be a boolean")
    override_unit = None
    if unit_override_code is not None:
        override_unit = resolve_insunits(unit_override_code)
        if not override_unit.is_resolved:
            raise ValueError("unit_override_code must identify a supported linear unit")

    path, _size, document = _load_document(file_path, max_file_bytes)
    source_unit = resolve_insunits(int(document.header.get("$INSUNITS", 0) or 0))
    unit = override_unit if override_unit is not None else source_unit

    source_type_counts: Counter[str] = Counter()
    for source_index, source_entity in enumerate(document.modelspace()):
        if source_index >= max_entities:
            raise DxfImportError(
                f"DXF exceeds the configured Modelspace entity limit ({max_entities})"
            )
        source_type_counts[str(source_entity.dxftype()).upper()] += 1
    source_entity_count = sum(source_type_counts.values())

    layer_records: list[DxfLayerMetadata] = []
    for layer_index, layer in enumerate(document.layers):
        if layer_index >= MAX_LAYER_COUNT_LIMIT:
            raise DxfImportError(
                f"DXF exceeds the layer count safety limit ({MAX_LAYER_COUNT_LIMIT})"
            )
        layer_records.append(
            DxfLayerMetadata(
                name=str(layer.dxf.name),
                color=int(layer.dxf.color),
                is_off=bool(layer.is_off()),
                is_frozen=bool(layer.is_frozen()),
                is_locked=bool(layer.is_locked()),
            )
        )
    layers = tuple(layer_records)
    expanded_type_counts: Counter[str] = Counter()
    measurements: list[DxfPathMeasurement] = []
    layer_totals: dict[str, float] = defaultdict(float)
    layer_counts: dict[str, int] = defaultdict(int)
    warnings: set[str] = set()
    total = 0.0
    measured_count = 0
    expanded_count = 0

    for entity, source_index, source_handle, layer, instance_path in _iter_modelspace_leaves(
        document,
        max_entities=max_entities,
        max_block_depth=max_block_depth,
        warnings=warnings,
    ):
        expanded_count += 1
        kind = str(entity.dxftype()).upper()
        expanded_type_counts[kind] += 1
        entity_handle = entity.dxf.get("handle")
        handle = str(entity_handle) if entity_handle is not None else source_handle
        try:
            length, method, used_tolerance, warning = _measure_entity(
                entity, spline_tolerance
            )
        except (AttributeError, TypeError, ValueError, OverflowError) as exc:
            length, method, used_tolerance = None, None, None
            warning = f"Unable to measure {kind}: {exc}"

        if (
            length is None
            and warning is None
            and kind not in NON_PATH_ENTITY_TYPES
        ):
            warning = (
                f"Unsupported DXF entity type {kind}; it was not included "
                "in laser path length totals."
            )

        length_mm = (
            length * unit.millimeters_per_unit
            if length is not None and unit.is_resolved
            else None
        )
        if length is not None:
            if not isfinite(length) or length < 0.0:
                length = None
                length_mm = None
                warning = (
                    f"Unable to measure {kind}: computed path length is "
                    "non-finite or negative."
                )
            elif length_mm is not None and not isfinite(length_mm):
                length = None
                length_mm = None
                warning = (
                    f"Unable to measure {kind}: converted millimeter length "
                    "is non-finite."
                )
            else:
                next_total = total + length
                next_layer_total = layer_totals[layer] + length
                if not isfinite(next_total) or not isfinite(next_layer_total):
                    length = None
                    length_mm = None
                    warning = (
                        f"Unable to measure {kind}: accumulated path total "
                        "would exceed the finite numeric range."
                    )
                else:
                    total = next_total
                    layer_totals[layer] = next_layer_total
                    layer_counts[layer] += 1
        if include_measurements:
            measurements.append(
                DxfPathMeasurement(
                    source_index=source_index,
                    handle=handle,
                    entity_type=kind,
                    layer=layer,
                    length_drawing_units=length,
                    length_mm=length_mm,
                    method=method,
                    tolerance_drawing_units=used_tolerance,
                    warning=warning,
                    instance_path=instance_path,
                )
            )
        if length is not None:
            measured_count += 1
        if warning:
            warnings.add(warning)

    by_layer = tuple(
        DxfLayerLength(
            layer=layer,
            path_count=layer_counts[layer],
            total_length_drawing_units=layer_totals[layer],
            total_length_mm=(
                layer_totals[layer] * unit.millimeters_per_unit
                if unit.is_resolved
                else None
            ),
        )
        for layer in sorted(layer_totals)
    )
    if not unit.is_resolved:
        warnings.add(
            "Drawing units are unresolved; lengths are in raw drawing units, "
            "not millimeters."
        )

    return DxfMeasurementReport(
        file_name=path.name,
        dxf_version=str(document.dxfversion),
        unit=unit,
        layers=layers,
        entity_count=source_entity_count,
        source_entity_type_counts=tuple(sorted(source_type_counts.items())),
        expanded_entity_count=expanded_count,
        expanded_entity_type_counts=tuple(sorted(expanded_type_counts.items())),
        measured_path_count=measured_count,
        total_length_drawing_units=total,
        total_length_mm=total * unit.millimeters_per_unit if unit.is_resolved else None,
        by_layer=by_layer,
        measurements=tuple(measurements),
        warnings=tuple(sorted(warnings)),
    )
