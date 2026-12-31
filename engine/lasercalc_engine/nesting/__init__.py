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
from lasercalc_engine.nesting.grouping import (
    ContourGroupingDiagnostic,
    ContourGroupingResult,
    PartGeometry,
    group_closed_contours,
)

from lasercalc_engine.nesting.grouping import (\n    ContourGroupingDiagnostic,\n    ContourGroupingResult,\n    PartGeometry,\n    group_closed_contours,\n)\nfrom lasercalc_engine.nesting.placement_engine import (\n    DEFAULT_MAX_CANDIDATES_PER_PART,\n    MAX_CANDIDATES_PER_PART,\n    NestingResult,\n    SheetLayout,\n    UnplacedPart,\n    nest_parts_multi_sheet,\n)\nfrom lasercalc_engine.nesting.placement_geometry import (\n    PlacementDiagnostic,\n    PlacementGeometryError,\n    PlacementValidationResult,\n    PlacedPartGeometry,\n    transform_part_geometry,\n    validate_placement_candidate,\n)\nfrom lasercalc_engine.nesting.placement_config import (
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
    "ContourGroupingDiagnostic",
    "ContourGroupingResult",
    "PartGeometry",
    "group_closed_contours",
    "NormalizedPath",
    "Point2D",
    "normalize_dxf_entity",
]
