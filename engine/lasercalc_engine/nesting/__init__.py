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

__all__ = [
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
