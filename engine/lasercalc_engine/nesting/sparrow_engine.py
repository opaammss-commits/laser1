"""Sparrow-backed multi-sheet optimizer with LaserCalc-owned validation.

The existing bounded multi-sheet optimizer supplies a safe initial bin assignment.
Sparrow then re-optimizes each bin and attempts bounded pairwise sheet consolidation.
Every proposed result is transformed back into LaserCalc geometry and revalidated;
Sparrow output is never trusted as the final geometry authority.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Callable, Sequence

from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.placement_config import SheetUsableBounds, build_sheet_usable_bounds
from lasercalc_engine.nesting.placement_engine import (
    LayoutValidationDiagnostic,
    NestingCancelledError,
    NestingResult,
    SheetLayout,
    UnplacedPart,
)
from lasercalc_engine.nesting.optimizer import nest_parts_optimized
from lasercalc_engine.nesting.placement_geometry import (
    PlacedPartGeometry,
    transform_part_geometry,
    validate_placement_candidate,
)
from lasercalc_engine.nesting.sparrow_bridge import (
    SparrowStripResult,
    run_sparrow_strip,
)


def _material_area(part: PartGeometry) -> float:
    return max(0.0, part.outer.area_mm2 - sum(void.area_mm2 for void in part.internal_voids))



def _operation_paths_within_bounds(candidate: PlacedPartGeometry, bounds: SheetUsableBounds) -> bool:
    for operation in candidate.operation_paths:
        for point in operation.points:
            if (
                point.x_mm < bounds.min_x_mm - 1e-8
                or point.y_mm < bounds.min_y_mm - 1e-8
                or point.x_mm > bounds.max_x_mm + 1e-8
                or point.y_mm > bounds.max_y_mm + 1e-8
            ):
                return False
    return True

def _rebuild_sheet(
    parts: Sequence[PartGeometry],
    solution: SparrowStripResult,
    *,
    sheet_index: int,
    sheet_width_mm: float,
    sheet_height_mm: float,
    edge_margin_mm: float,
    spacing_mm: float,
) -> SheetLayout | None:
    bounds = build_sheet_usable_bounds(sheet_width_mm, sheet_height_mm, edge_margin_mm)
    if solution.strip_width_mm > bounds.width_mm + 1e-5:
        return None
    if len(solution.transforms) != len(parts):
        return None

    placed: list[PlacedPartGeometry] = []
    for transform in solution.transforms:
        if not 0 <= transform.part_index < len(parts):
            return None
        try:
            candidate = transform_part_geometry(
                parts[transform.part_index],
                rotation_degrees=transform.rotation_degrees,
                offset_x_mm=transform.offset_x_mm + edge_margin_mm,
                offset_y_mm=transform.offset_y_mm + edge_margin_mm,
            )
            checked = validate_placement_candidate(
                candidate,
                sheet_bounds=bounds,
                spacing_mm=spacing_mm,
                placed_parts=tuple(placed),
            )
        except (TypeError, ValueError):
            return None
        if not checked.valid or not _operation_paths_within_bounds(candidate, bounds):
            return None
        placed.append(candidate)

    usable_area = bounds.width_mm * bounds.height_mm
    material_area = sum(_material_area(item.source_part) for item in placed)
    return SheetLayout(
        sheet_index=sheet_index,
        usable_bounds=bounds,
        placements=tuple(placed),
        usable_area_mm2=usable_area,
        material_area_mm2=material_area,
        waste_area_mm2=max(0.0, usable_area - material_area),
    )



def _shrink_layout_to_contents(
    layout: SheetLayout,
    *,
    edge_margin_mm: float,
    bed_width_mm: float,
    bed_height_mm: float,
    spacing_mm: float,
) -> SheetLayout:
    """Crop an auto-sized sheet to the smallest axis-aligned part envelope + margins."""
    if not layout.placements:
        return layout
    all_points = [
        point
        for item in layout.placements
        for point in (
            *item.outer_points,
            *(point for operation in item.operation_paths for point in operation.points),
        )
    ]
    min_x = min(point.x_mm for point in all_points)
    min_y = min(point.y_mm for point in all_points)
    max_x = max(point.x_mm for point in all_points)
    max_y = max(point.y_mm for point in all_points)
    width = max_x - min_x + 2.0 * edge_margin_mm
    height = max_y - min_y + 2.0 * edge_margin_mm
    if width > bed_width_mm + 1e-5 or height > bed_height_mm + 1e-5:
        raise ValueError("Auto-sized material sheet would exceed the configured machine bed")
    bounds = SheetUsableBounds(
        min_x_mm=edge_margin_mm,
        min_y_mm=edge_margin_mm,
        max_x_mm=width - edge_margin_mm,
        max_y_mm=height - edge_margin_mm,
    )
    shift_x = edge_margin_mm - min_x
    shift_y = edge_margin_mm - min_y
    shifted: list[PlacedPartGeometry] = []
    for old in layout.placements:
        candidate = transform_part_geometry(
            old.source_part,
            rotation_degrees=old.rotation_degrees,
            offset_x_mm=old.offset_x_mm + shift_x,
            offset_y_mm=old.offset_y_mm + shift_y,
        )
        checked = validate_placement_candidate(
            candidate,
            sheet_bounds=bounds,
            spacing_mm=spacing_mm,
            placed_parts=tuple(shifted),
        )
        if not checked.valid or not _operation_paths_within_bounds(candidate, bounds):
            raise ValueError("Auto-sized sheet failed independent geometry validation")
        shifted.append(candidate)
    usable_area = bounds.width_mm * bounds.height_mm
    material_area = sum(_material_area(item.source_part) for item in shifted)
    return replace(
        layout,
        usable_bounds=bounds,
        placements=tuple(shifted),
        usable_area_mm2=usable_area,
        material_area_mm2=material_area,
        waste_area_mm2=max(0.0, usable_area - material_area),
    )

def nest_parts_sparrow_multisheet(
    parts: tuple[PartGeometry, ...] | list[PartGeometry],
    *,
    sheet_width_mm: float,
    sheet_height_mm: float,
    edge_margin_mm: float,
    spacing_mm: float,
    rotation_step_degrees: float,
    max_merge_attempts: int = 12,
    sparrow_time_limit_seconds: int = 1,
    sparrow_workers: int | None = None,
    sparrow_executable: str | None = None,
    sheet_mode: str = "fixed",
    cancel_check: Callable[[], bool] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    placement_snapshot_callback: Callable[[int, int, str, tuple[tuple[object, ...], ...], int], None] | None = None,
    **baseline_options: object,
) -> NestingResult:
    """Run Sparrow on baseline sheet bins, then attempt bounded bin consolidation.

    The baseline allocator is retained as a feasibility fallback during V6
    qualification. A Sparrow proposal is accepted only after independent checks.
    """
    if sheet_mode not in {"fixed", "auto"}:
        raise ValueError("sheet_mode must be fixed or auto")
    if isinstance(max_merge_attempts, bool) or not isinstance(max_merge_attempts, int) or not 0 <= max_merge_attempts <= 100:
        raise ValueError("max_merge_attempts must be an integer between 0 and 100")
    if isinstance(sparrow_time_limit_seconds, bool) or not isinstance(sparrow_time_limit_seconds, int) or not 1 <= sparrow_time_limit_seconds <= 60:
        raise ValueError("sparrow_time_limit_seconds must be an integer between 1 and 60")

    baseline = nest_parts_optimized(
        parts,
        cancel_check=cancel_check,
        progress_callback=progress_callback,
        placement_snapshot_callback=placement_snapshot_callback,
        sheet_width_mm=sheet_width_mm,
        sheet_height_mm=sheet_height_mm,
        edge_margin_mm=edge_margin_mm,
        spacing_mm=spacing_mm,
        rotation_step_degrees=rotation_step_degrees,
        **baseline_options,
    )
    if cancel_check is not None and cancel_check():
        raise NestingCancelledError("Nesting job cancelled")

    bins: list[tuple[PartGeometry, ...]] = [
        tuple(placed.source_part for placed in sheet.placements)
        for sheet in baseline.sheets
    ]
    layouts: list[SheetLayout] = list(baseline.sheets)

    def solve_bin(
        bin_parts: tuple[PartGeometry, ...],
        sheet_index: int,
        workers_override: int | None = None,
    ) -> SheetLayout | None:
        if cancel_check is not None and cancel_check():
            raise NestingCancelledError("Nesting job cancelled")
        if not bin_parts:
            return None
        candidate = run_sparrow_strip(
                bin_parts,
                strip_height_mm=sheet_height_mm - 2.0 * edge_margin_mm,
                spacing_mm=spacing_mm,
                rotation_step_degrees=rotation_step_degrees,
                time_limit_seconds=sparrow_time_limit_seconds,
                seed=sheet_index + 20270102,
                workers=sparrow_workers if workers_override is None else workers_override,
                executable=sparrow_executable,
                cancel_check=cancel_check,
            )
        return _rebuild_sheet(
            bin_parts,
            candidate,
            sheet_index=sheet_index,
            sheet_width_mm=sheet_width_mm,
            sheet_height_mm=sheet_height_mm,
            edge_margin_mm=edge_margin_mm,
            spacing_mm=spacing_mm,
        )

    # Sparrow re-optimizes every baseline bin in parallel. Each process is
    # restricted to one native worker to avoid CPU oversubscription; the whole
    # sheet portfolio runs with a bounded pool and deterministic per-sheet seeds.
    if len(bins) == 1:
        candidate = solve_bin(bins[0], 0)
        if candidate is not None:
            layouts[0] = candidate
    elif bins:
        with ThreadPoolExecutor(max_workers=min(4, len(bins))) as pool:
            futures = {
                index: pool.submit(solve_bin, bin_parts, index, 1)
                for index, bin_parts in enumerate(bins)
            }
            for index in sorted(futures):
                candidate = futures[index].result()
                if candidate is not None:
                    layouts[index] = candidate
                if progress_callback is not None:
                    progress_callback(index + 1, len(bins) + max_merge_attempts)

    # Give Sparrow a bounded second chance at parts the baseline allocator
    # could not place. Try the complete remainder first, then individual parts.
    remaining_unplaced = list(baseline.unplaced_parts)
    if remaining_unplaced:
        if any(not 0 <= item.part_index < len(parts) for item in remaining_unplaced):
            raise ValueError("Baseline returned an invalid unplaced part index")
        # Keep recovery bounded on very large files: prioritize the largest
        # solid contours, which are the most consequential placement failures.
        recovery_records = sorted(
            remaining_unplaced,
            key=lambda item: (-parts[item.part_index].outer.area_mm2, item.part_index),
        )[:8]
        recovery_ids = {item.part_index for item in recovery_records}
        deferred_unplaced = [
            item for item in remaining_unplaced if item.part_index not in recovery_ids
        ]
        remainder_parts = tuple(parts[item.part_index] for item in recovery_records)
        combined_candidate = solve_bin(remainder_parts, 7000)
        if combined_candidate is not None:
            bins.append(remainder_parts)
            layouts.append(replace(combined_candidate, sheet_index=len(layouts)))
            remaining_unplaced = deferred_unplaced
        else:
            still_unplaced: list[UnplacedPart] = list(deferred_unplaced)
            for record in recovery_records:
                if cancel_check is not None and cancel_check():
                    raise NestingCancelledError("Nesting job cancelled")
                candidate = solve_bin((parts[record.part_index],), 8000 + record.part_index)
                if candidate is None:
                    still_unplaced.append(record)
                else:
                    bins.append((parts[record.part_index],))
                    layouts.append(replace(candidate, sheet_index=len(layouts)))
            remaining_unplaced = still_unplaced

    # Try consolidating the least-filled sheets first. Each accepted merge
    # strictly reduces the sheet count; attempts and per-attempt time are bounded.
    attempts = 0
    while len(bins) > 1 and attempts < max_merge_attempts:
        if cancel_check is not None and cancel_check():
            raise NestingCancelledError("Nesting job cancelled")
        usable_area_for_order = max(
            0.0,
            (sheet_width_mm - 2.0 * edge_margin_mm)
            * (sheet_height_mm - 2.0 * edge_margin_mm),
        )
        order = sorted(
            range(len(layouts)),
            key=lambda i: (
                sum(part.outer.area_mm2 for part in bins[i]) / max(usable_area_for_order, 1e-9),
                i,
            ),
        )
        merged = False
        for left_pos in range(len(order)):
            for right_pos in range(left_pos + 1, len(order)):
                if attempts >= max_merge_attempts:
                    break
                left, right = order[left_pos], order[right_pos]
                combined = bins[left] + bins[right]
                usable_area = max(
                    0.0,
                    (sheet_width_mm - 2.0 * edge_margin_mm)
                    * (sheet_height_mm - 2.0 * edge_margin_mm),
                )
                # Outer contours are solid for no-hole nesting. If their
                # combined area already exceeds the usable sheet area, no
                # Sparrow search can possibly consolidate this pair.
                solid_area = sum(part.outer.area_mm2 for part in combined)
                if solid_area > usable_area + 1e-6:
                    continue
                attempts += 1
                candidate = solve_bin(combined, attempts + 1000)
                if candidate is None:
                    continue
                # Reassign stable sheet indices after removing the second bin.
                bins[left] = combined
                bins.pop(right)
                layouts[left] = replace(candidate, sheet_index=left)
                layouts.pop(right)
                layouts = [replace(item, sheet_index=i) for i, item in enumerate(layouts)]
                merged = True
                break
            if merged or attempts >= max_merge_attempts:
                break
        if not merged:
            break

    diagnostics: list[LayoutValidationDiagnostic] = []
    final_layouts: list[SheetLayout] = []
    for sheet_index, layout in enumerate(layouts):
        bounds = layout.usable_bounds
        checked_parts: list[PlacedPartGeometry] = []
        for placement_index, placement in enumerate(layout.placements):
            if not _operation_paths_within_bounds(placement, bounds):
                raise ValueError("An operation path extends outside the sheet's usable area")
            validation = validate_placement_candidate(
                placement,
                sheet_bounds=bounds,
                spacing_mm=spacing_mm,
                placed_parts=tuple(checked_parts),
            )
            for diagnostic in validation.diagnostics:
                diagnostics.append(LayoutValidationDiagnostic(
                    sheet_index, placement_index, diagnostic.code, diagnostic.message
                ))
            checked_parts.append(placement)
        final_layouts.append(replace(layout, sheet_index=sheet_index))

    # If any final validation unexpectedly fails, return the untouched baseline.
    if diagnostics:
        return baseline

    if sheet_mode == "auto":
        final_layouts = [
            _shrink_layout_to_contents(
                item,
                edge_margin_mm=edge_margin_mm,
                bed_width_mm=sheet_width_mm,
                bed_height_mm=sheet_height_mm,
                spacing_mm=spacing_mm,
            )
            for item in final_layouts
        ]

    if placement_snapshot_callback is not None:
        placement_snapshot_callback(
            len(parts), len(parts), "sparrow_v6_final",
            tuple(tuple(sheet.placements) for sheet in final_layouts),
            baseline.candidate_evaluations,
        )

    return NestingResult(
        sheets=tuple(final_layouts),
        unplaced_parts=tuple(remaining_unplaced),
        candidate_evaluations=baseline.candidate_evaluations,
        layout_diagnostics=(),
    )
