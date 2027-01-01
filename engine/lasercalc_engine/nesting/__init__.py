"""LaserCalc-owned nesting geometry and placement core."""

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
    IgnoredSourcePath,
    PartOperationPath,
    PartGeometry,
    group_closed_contours,
)
from lasercalc_engine.nesting.placement_config import (
    PlacementSettingsError,
    SheetUsableBounds,
    build_sheet_usable_bounds,
    generate_rotation_angles,
    validate_part_spacing_mm,
)
from lasercalc_engine.nesting.placement_geometry import (
    PlacementDiagnostic,
    PlacementGeometryError,
    PlacementValidationResult,
    PlacedPartGeometry,
    transform_part_geometry,
    validate_placement_candidate,
)
from lasercalc_engine.nesting.dxf_export import (
    DxfExportCancelledError,
    DxfExportError,
    DxfExportReport,
    ExportedSheet,
    export_nesting_result,
    verify_exported_sheet,
)
from lasercalc_engine.nesting.optimizer import (
    DEFAULT_OPTIMIZATION_STRATEGIES,
    estimate_sheet_lower_bound,
    nest_parts_optimized,
)
from lasercalc_engine.nesting.sparrow_engine import nest_parts_sparrow_multisheet
from lasercalc_engine.nesting.placement_engine import (
    NestingCancelledError,
    DEFAULT_MAX_CANDIDATES_PER_PART,
    LayoutValidationDiagnostic,
    MAX_CANDIDATES_PER_PART,
    NestingResult,
    SheetLayout,
    UnplacedPart,
    nest_parts_multi_sheet,
)

__all__ = [
    "DxfExportCancelledError",
    "DxfExportError",
    "DxfExportReport",
    "ExportedSheet",
    "export_nesting_result",
    "verify_exported_sheet",
    "ContourGroupingDiagnostic",
    "ContourGroupingResult",
    "IgnoredSourcePath",
    "PartOperationPath",
    "PartGeometry",
    "group_closed_contours",
    "PlacementSettingsError",
    "SheetUsableBounds",
    "build_sheet_usable_bounds",
    "generate_rotation_angles",
    "validate_part_spacing_mm",
    "PlacementDiagnostic",
    "PlacementGeometryError",
    "PlacementValidationResult",
    "PlacedPartGeometry",
    "transform_part_geometry",
    "validate_placement_candidate",
    "DEFAULT_OPTIMIZATION_STRATEGIES",
    "estimate_sheet_lower_bound",
    "nest_parts_optimized",
    "nest_parts_sparrow_multisheet",
    "NestingCancelledError",
    "DEFAULT_MAX_CANDIDATES_PER_PART",
    "LayoutValidationDiagnostic",
    "MAX_CANDIDATES_PER_PART",
    "NestingResult",
    "SheetLayout",
    "UnplacedPart",
    "nest_parts_multi_sheet",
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
