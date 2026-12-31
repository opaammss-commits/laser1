"""Deterministic, bounded placement settings primitives for Nesting V3 Phase 2."""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, isfinite

MAX_ROTATION_CANDIDATES = 3_600


class PlacementSettingsError(ValueError):
    """Raised when sheet or rotation settings are unsafe."""


@dataclass(frozen=True, slots=True)
class SheetUsableBounds:
    """Rectangular sheet area remaining after applying the edge margin."""

    min_x_mm: float
    min_y_mm: float
    max_x_mm: float
    max_y_mm: float

    @property
    def width_mm(self) -> float:
        return self.max_x_mm - self.min_x_mm

    @property
    def height_mm(self) -> float:
        return self.max_y_mm - self.min_y_mm


def generate_rotation_angles(step_degrees: float) -> tuple[float, ...]:
    """Return stable unique angles in [0, 360), starting at zero degrees.

    The number of candidates is bounded so an extremely small user-entered step
    cannot allocate an unbounded list or stall the desktop application.
    """
    if isinstance(step_degrees, bool) or not isinstance(step_degrees, (int, float)):
        raise PlacementSettingsError("Rotation step must be a finite number greater than zero")
    step = float(step_degrees)
    if not isfinite(step) or step <= 0.0 or step > 360.0:
        raise PlacementSettingsError("Rotation step must be in the range (0, 360] degrees")

    count = ceil(360.0 / step)
    if count > MAX_ROTATION_CANDIDATES:
        raise PlacementSettingsError(
            f"Rotation step creates more than {MAX_ROTATION_CANDIDATES} candidates"
        )
    # Rounding suppresses floating-point representation noise while preserving
    # practical angular precision far beyond laser-cutting needs.
    angles = tuple(round(index * step, 10) for index in range(count))
    return tuple(angle for angle in angles if angle < 360.0)


def validate_part_spacing_mm(spacing_mm: float) -> float:
    """Validate the user-configured minimum gap between distinct parts."""
    if isinstance(spacing_mm, bool) or not isinstance(spacing_mm, (int, float)):
        raise PlacementSettingsError("Part spacing must be a finite non-negative number")
    spacing = float(spacing_mm)
    if not isfinite(spacing) or spacing < 0.0:
        raise PlacementSettingsError("Part spacing must be a finite non-negative number")
    return spacing


def build_sheet_usable_bounds(
    width_mm: float,
    height_mm: float,
    edge_margin_mm: float,
) -> SheetUsableBounds:
    """Return the usable sheet rectangle after a symmetric edge margin."""
    values = (width_mm, height_mm, edge_margin_mm)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
        raise PlacementSettingsError("Sheet dimensions and edge margin must be finite numbers")
    width, height, margin = (float(value) for value in values)
    if not all(isfinite(value) for value in (width, height, margin)):
        raise PlacementSettingsError("Sheet dimensions and edge margin must be finite numbers")
    if width <= 0.0 or height <= 0.0:
        raise PlacementSettingsError("Sheet width and height must be greater than zero")
    if margin < 0.0:
        raise PlacementSettingsError("Sheet edge margin cannot be negative")
    if margin * 2.0 >= width or margin * 2.0 >= height:
        raise PlacementSettingsError("Sheet edge margin leaves no usable area")

    return SheetUsableBounds(
        min_x_mm=margin,
        min_y_mm=margin,
        max_x_mm=width - margin,
        max_y_mm=height - margin,
    )
