"""Abstract nesting solver interface seam (Tier 1 -> Tier 2 -> Tier 3A/3B).

Phase 0 defines only the architectural contract so future nesting tiers and
optional Rust solvers can plug in without modifying UI or database layers.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class NestingRequest:
    sheet_width_mm: float
    sheet_height_mm: float
    spacing_mm: float
    margin_mm: float
    allow_rotation: bool
    tier: str  # "tier1_core" | "tier2_polygon" | "tier3a_hole_in_hole" | "tier3b_irregular"
    seed: int = 42


@dataclass(frozen=True)
class NestingResult:
    sheets_used: int
    utilization_pct: float
    waste_pct: float
    placed_count: int
    unplaced_count: int


class NestingSolver(ABC):
    @abstractmethod
    def solve(
        self,
        request: NestingRequest,
        *,
        is_cancelled: Callable[[], bool],
        on_progress: Callable[[int, str], None],
    ) -> NestingResult:
        """Compute deterministic nesting layout."""
