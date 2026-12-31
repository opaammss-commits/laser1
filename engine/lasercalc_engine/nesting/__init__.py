"""LaserCalc-owned nesting geometry core."""

from lasercalc_engine.nesting.geometry import (
    GeometryNormalizationError,
    NormalizedPath,
    Point2D,
    normalize_dxf_entity,
)
from lasercalc_engine.nesting.dxf_import import (
    DxfGeometryImportReport,
    ImportedGeometryPath,
    RejectedGeometryEntity,
    import_dxf_geometry,
)
from lasercalc_engine.nesting.topology import (
    GeometryTopologyError,
    ValidatedContour,
    validate_closed_contour,
)

from lasercalc_engine.nesting.placement_config import (
    PlacementSettingsError,
    SheetUsableBounds,
    build_sheet_usable_bounds,
    generate_rotation_angles,
    validate_part_spacing_mm,
)

__all__ = [
    "PlacementSettingsError",
    "SheetUsableBounds",
    "build_sheet_usable_bounds",
    "generate_rotation_angles",
    "validate_part_spacing_mm",
    "DxfGeometryImportReport",
    "ImportedGeometryPath",
    "RejectedGeometryEntity",
    "import_dxf_geometry",
    "GeometryNormalizationError",
    "GeometryTopologyError",
    "ValidatedContour",
    "validate_closed_contour",
    "NormalizedPath",
    "Point2D",
    "normalize_dxf_entity",
]
