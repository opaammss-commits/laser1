"""Framed stdio JSON-RPC 2.0 server for the LaserCalc Python compute sidecar."""
from __future__ import annotations

import logging
import platform
from dataclasses import asdict
import threading
import time
import uuid
from typing import Any, BinaryIO

from lasercalc_engine import PROTOCOL_VERSION, __version__
from lasercalc_engine.dxf.measure import measure_modelspace_paths
from lasercalc_engine.dxf.operations import classify_layer_operations
from lasercalc_engine.dxf.time_estimation import (
    VectorMachineProfile,
    estimate_vector_job_time,
)
from lasercalc_engine.dxf.raster_estimation import (
    RasterJobInput,
    RasterMachineProfile,
    estimate_raster_job_time,
)
from lasercalc_engine.dxf.metadata import DxfImportError
from lasercalc_engine.dxf.preview import build_dxf_preview
from lasercalc_engine.rpc.framing import FrameError, read_frame, write_frame
from lasercalc_engine.rpc.jobs import JobRegistry
from pathlib import Path
from lasercalc_engine.nesting import (
    import_dxf_geometry,
    group_closed_contours,
    nest_parts_optimized,
    export_nesting_result,
    DxfExportCancelledError,
)
from lasercalc_engine.nesting.placement_engine import (
    NestingCancelledError,
    NestingAcceptedError,
    build_result_from_accepted_snapshot,
)

logger = logging.getLogger(__name__)

# Standard JSON-RPC 2.0 error codes
ERR_PARSE = -32700
ERR_INVALID_REQUEST = -32600
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_PARAMS = -32602
ERR_INTERNAL = -32603
ERR_SERVER_BUSY = -32000
MAX_ACTIVE_JOBS = 8
MAX_NESTING_PREVIEW_POINTS = 100_000

CAPABILITIES = [
    "engine.ping",
    "job.demo",
    "job.cancel",
    "dxf.analyze",
    "dxf.preview",
    "raster.estimate",
    "nesting.run",
    "nesting.accept",
]


class RpcServer:
    def __init__(self, reader: BinaryIO, writer: BinaryIO) -> None:
        self._reader = reader
        self._writer = writer
        self._write_lock = threading.Lock()
        self._jobs = JobRegistry()
        self._workers: list[threading.Thread] = []
        self._stop_event = threading.Event()

    def serve_forever(self) -> int:
        logger.info("LaserCalc engine sidecar started (protocol %s)", PROTOCOL_VERSION)
        while not self._stop_event.is_set():
            try:
                msg = read_frame(self._reader)
            except FrameError as exc:
                logger.warning("Malformed incoming frame; closing RPC input: %s", exc)
                self._send_error(None, ERR_PARSE, str(exc))
                # A framing violation may leave the stream position ambiguous.
                # Never interpret subsequent bytes as a new request.
                break
            if msg is None:
                logger.info("EOF received on stdin; shutting down cleanly")
                break
            self._dispatch(msg)

        # Stop cooperative workers before exiting, with one shared deadline.
        self._jobs.cancel_all()
        deadline = time.monotonic() + 2.0
        for thread in self._workers:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            thread.join(timeout=remaining)
        return 0

    def _dispatch(self, msg: dict[str, Any]) -> None:
        if msg.get("jsonrpc") != "2.0":
            self._send_error(msg.get("id"), ERR_INVALID_REQUEST, "Expected jsonrpc '2.0'")
            return

        req_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params", {})

        if not isinstance(method, str) or not method:
            self._send_error(req_id, ERR_INVALID_REQUEST, "Missing or invalid method name")
            return
        if not isinstance(params, dict):
            self._send_error(req_id, ERR_INVALID_PARAMS, "Params must be a JSON object")
            return

        try:
            if method == "engine.ping":
                result = {
                    "engine_version": __version__,
                    "protocol_version": PROTOCOL_VERSION,
                    "python_version": platform.python_version(),
                    "capabilities": list(CAPABILITIES),
                    "financial_math_enabled": False,
                }
                self._send_result(req_id, result)
            elif method == "job.demo":
                self._start_demo_job(req_id, params)
            elif method == "dxf.analyze":
                self._analyze_dxf(req_id, params)
            elif method == "dxf.preview":
                self._preview_dxf(req_id, params)
            elif method == "raster.estimate":
                self._estimate_raster(req_id, params)
            elif method == "nesting.run":
                self._start_nesting_job(req_id, params)
            elif method == "nesting.accept":
                job_id = params.get("job_id")
                snapshot_sequence = params.get("snapshot_sequence")
                if not isinstance(job_id, str) or not job_id:
                    self._send_error(req_id, ERR_INVALID_PARAMS, "job_id string is required")
                    return
                if isinstance(snapshot_sequence, bool) or not isinstance(snapshot_sequence, int) or snapshot_sequence < 1:
                    self._send_error(req_id, ERR_INVALID_PARAMS, "snapshot_sequence must be a positive integer")
                    return
                accepted = self._jobs.accept(job_id, snapshot_sequence)
                logger.info(
                    "Nesting acceptance request job=%s snapshot=%s accepted=%s",
                    job_id, snapshot_sequence, accepted,
                )
                self._send_result(req_id, {
                    "job_id": job_id,
                    "snapshot_sequence": snapshot_sequence,
                    "accepted": accepted,
                })
            elif method == "job.cancel":
                job_id = params.get("job_id")
                if not isinstance(job_id, str) or not job_id:
                    self._send_error(req_id, ERR_INVALID_PARAMS, "job_id string is required")
                    return
                cancelled = self._jobs.cancel(job_id)
                self._send_result(req_id, {"job_id": job_id, "cancelled": cancelled})
            elif method == "engine.shutdown":
                self._send_result(req_id, {"shutting_down": True})
                self._stop_event.set()
            else:
                self._send_error(req_id, ERR_METHOD_NOT_FOUND, f"Unknown method: {method}")
        except Exception as exc:  # pragma: no cover - defensive boundary
            logger.exception("Unhandled RPC error for method %s", method)
            self._send_error(req_id, ERR_INTERNAL, str(exc))

    def _estimate_raster(self, req_id: Any, params: dict[str, Any]) -> None:
        job_data = params.get("job")
        profile_data = params.get("profile")
        if not isinstance(job_data, dict) or not isinstance(profile_data, dict):
            self._send_error(
                req_id,
                ERR_INVALID_PARAMS,
                "job and profile objects are required",
            )
            return

        job_fields = {"width_pixels", "height_pixels", "dpi_x", "dpi_y"}
        profile_fields = {
            "scan_speed_mm_per_min",
            "rapid_speed_mm_per_min",
            "acceleration_mm_per_s2",
            "overscan_mm",
            "bidirectional",
            "pass_count",
            "line_start_overhead_seconds",
            "calibration_factor",
        }
        required_profile_fields = {
            "scan_speed_mm_per_min",
            "rapid_speed_mm_per_min",
            "acceleration_mm_per_s2",
        }
        if (
            set(job_data) - job_fields
            or set(profile_data) - profile_fields
            or not required_profile_fields.issubset(profile_data)
        ):
            self._send_error(
                req_id,
                ERR_INVALID_PARAMS,
                "job or profile contains unsupported fields",
            )
            return

        numeric_job_fields = {"dpi_x", "dpi_y"}
        numeric_profile_fields = {
            "scan_speed_mm_per_min",
            "rapid_speed_mm_per_min",
            "acceleration_mm_per_s2",
            "overscan_mm",
            "line_start_overhead_seconds",
            "calibration_factor",
        }
        if (
            any(
                isinstance(job_data.get(key), bool)
                or not isinstance(job_data.get(key), (int, float))
                for key in numeric_job_fields
            )
            or any(
                key in profile_data
                and (
                    isinstance(profile_data[key], bool)
                    or not isinstance(profile_data[key], (int, float))
                )
                for key in numeric_profile_fields
            )
            or not isinstance(profile_data.get("bidirectional", True), bool)
            or isinstance(profile_data.get("pass_count", 1), bool)
            or not isinstance(profile_data.get("pass_count", 1), int)
        ):
            self._send_error(
                req_id,
                ERR_INVALID_PARAMS,
                "raster job/profile contains invalid numeric or boolean fields",
            )
            return

        try:
            report = estimate_raster_job_time(
                RasterJobInput(**job_data),
                RasterMachineProfile(**profile_data),
            )
        except (TypeError, ValueError) as exc:
            self._send_error(req_id, ERR_INVALID_PARAMS, str(exc))
            return

        self._send_result(req_id, report.to_dict())

    def _preview_dxf(self, req_id: Any, params: dict[str, Any]) -> None:
        file_path = params.get("file_path")
        if not isinstance(file_path, str) or not file_path.strip():
            self._send_error(req_id, ERR_INVALID_PARAMS, "file_path string is required")
            return
        unit_override_code = params.get("unit_override_code")
        if unit_override_code is not None and (
            isinstance(unit_override_code, bool) or not isinstance(unit_override_code, int)
        ):
            self._send_error(req_id, ERR_INVALID_PARAMS, "unit_override_code must be an integer when provided")
            return
        tolerance = params.get("tolerance", 0.5)
        if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
            self._send_error(req_id, ERR_INVALID_PARAMS, "tolerance must be a finite positive number")
            return
        try:
            result = build_dxf_preview(
                file_path,
                unit_override_code=unit_override_code,
                tolerance=tolerance,
            )
        except (DxfImportError, TypeError, ValueError) as exc:
            self._send_error(req_id, ERR_INVALID_PARAMS, str(exc))
            return
        self._send_result(req_id, result)

    def _analyze_dxf(self, req_id: Any, params: dict[str, Any]) -> None:
        file_path = params.get("file_path")
        if not isinstance(file_path, str) or not file_path.strip():
            self._send_error(req_id, ERR_INVALID_PARAMS, "file_path string is required")
            return

        unit_override_code = params.get("unit_override_code")
        if unit_override_code is not None and (
            isinstance(unit_override_code, bool) or not isinstance(unit_override_code, int)
        ):
            self._send_error(
                req_id,
                ERR_INVALID_PARAMS,
                "unit_override_code must be an integer when provided",
            )
            return

        layer_mapping = params.get("layer_mapping")
        vector_profile = params.get("vector_machine_profile")
        if layer_mapping is not None and (
            not isinstance(layer_mapping, dict)
            or any(
                not isinstance(layer, str) or not isinstance(operation, str)
                for layer, operation in layer_mapping.items()
            )
        ):
            self._send_error(
                req_id,
                ERR_INVALID_PARAMS,
                "layer_mapping must be an object of layer-name to operation strings",
            )
            return

        if vector_profile is not None and layer_mapping is None:
            self._send_error(
                req_id,
                ERR_INVALID_PARAMS,
                "vector_machine_profile requires an explicit layer_mapping",
            )
            return
        if vector_profile is not None:
            if not isinstance(vector_profile, dict):
                self._send_error(
                    req_id,
                    ERR_INVALID_PARAMS,
                    "vector_machine_profile must be an object",
                )
                return
            allowed_profile_keys = {
                "operation_speeds_mm_per_min",
                "acceleration_mm_per_s2",
                "pierce_delay_seconds",
                "pass_counts",
                "path_start_overhead_seconds",
                "calibration_factor",
                "operation_calibration_factors",
            }
            if set(vector_profile) - allowed_profile_keys:
                self._send_error(
                    req_id,
                    ERR_INVALID_PARAMS,
                    "vector_machine_profile contains unsupported fields",
                )
                return
            speeds = vector_profile.get("operation_speeds_mm_per_min")
            acceleration = vector_profile.get("acceleration_mm_per_s2")
            delays = vector_profile.get("pierce_delay_seconds", {})
            passes = vector_profile.get("pass_counts", {})
            path_overhead = vector_profile.get("path_start_overhead_seconds", 0.0)
            calibration = vector_profile.get("calibration_factor", 1.0)
            operation_calibration = vector_profile.get("operation_calibration_factors", {})
            if (
                not isinstance(speeds, dict)
                or any(
                    not isinstance(key, str)
                    or isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    for key, value in speeds.items()
                )
                or isinstance(acceleration, bool)
                or not isinstance(acceleration, (int, float))
                or not isinstance(delays, dict)
                or any(
                    not isinstance(key, str)
                    or isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    for key, value in delays.items()
                )
                or not isinstance(passes, dict)
                or any(
                    not isinstance(key, str)
                    or isinstance(value, bool)
                    or not isinstance(value, int)
                    for key, value in passes.items()
                )
                or isinstance(path_overhead, bool)
                or not isinstance(path_overhead, (int, float))
                or isinstance(calibration, bool)
                or not isinstance(calibration, (int, float))
                or not isinstance(operation_calibration, dict)
                or any(
                    not isinstance(key, str)
                    or isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    for key, value in operation_calibration.items()
                )
            ):
                self._send_error(
                    req_id,
                    ERR_INVALID_PARAMS,
                    "vector_machine_profile requires numeric operation speeds and acceleration",
                )
                return

        try:
            report = measure_modelspace_paths(
                file_path,
                unit_override_code=unit_override_code,
                include_measurements=layer_mapping is not None,
            )
            operation_report = (
                classify_layer_operations(report, layer_mapping)
                if layer_mapping is not None
                else None
            )
            time_report = (
                estimate_vector_job_time(
                    operation_report,
                    VectorMachineProfile(**vector_profile),
                )
                if vector_profile is not None and operation_report is not None
                else None
            )
        except (DxfImportError, TypeError, ValueError) as exc:
            self._send_error(req_id, ERR_INVALID_PARAMS, str(exc))
            return

        # Keep the RPC payload compact. Per-entity records are intentionally not
        # materialized for this summary endpoint, avoiding large JSON frames.
        result = {
            "analysis_version": "dxf-analysis-v1",
            "file_name": report.file_name,
            "dxf_version": report.dxf_version,
            "unit": asdict(report.unit),
            "layers": [asdict(layer) for layer in report.layers],
            "entity_count": report.entity_count,
            "source_entity_type_counts": dict(report.source_entity_type_counts),
            "expanded_entity_count": report.expanded_entity_count,
            "expanded_entity_type_counts": dict(report.expanded_entity_type_counts),
            "measured_path_count": report.measured_path_count,
            "total_length_drawing_units": report.total_length_drawing_units,
            "total_length_mm": report.total_length_mm,
            "by_layer": [asdict(item) for item in report.by_layer],
            "warnings": list(
                operation_report.warnings if operation_report is not None else report.warnings
            ),
        }
        if operation_report is not None:
            result["operation_summary"] = {
                "layer_mapping": dict(operation_report.layer_mapping),
                "assigned_layers": list(operation_report.assigned_layers),
                "unassigned_layers": list(operation_report.unassigned_layers),
                "by_operation": [asdict(item) for item in operation_report.by_operation],
            }
        if time_report is not None:
            result["vector_time_estimate"] = {
                "model": time_report.model,
                "total_classified_paths": time_report.total_classified_paths,
                "estimated_paths": time_report.estimated_paths,
                "total_motion_seconds": time_report.total_motion_seconds,
                "total_overhead_seconds": time_report.total_overhead_seconds,
                "total_estimated_seconds": time_report.total_estimated_seconds,
                "by_operation": [asdict(item) for item in time_report.by_operation],
                "warnings": list(time_report.warnings),
            }
        self._send_result(req_id, result)

    def _start_nesting_job(self, req_id: Any, params: dict[str, Any]) -> None:
        """Validate and run a versioned multi-file nesting job asynchronously."""
        allowed = {"schema_version", "files", "settings", "export", "operation_mapping"}
        required = {"schema_version", "operation_mapping", "files", "settings", "export"}
        if required - set(params) or set(params) - allowed or params.get("schema_version") != "nesting-rpc-v1":
            self._send_error(req_id, ERR_INVALID_PARAMS, "Unsupported, incomplete, or malformed nesting RPC schema")
            return
        operation_mapping = params.get("operation_mapping")
        supported_operations = {"CUT", "VECTOR_ENGRAVE", "SCORE", "IGNORE"}
        if (
            not isinstance(operation_mapping, dict)
            or not operation_mapping
            or any(
                not isinstance(layer, str) or not layer.strip()
                or not isinstance(operation, str) or operation not in supported_operations
                for layer, operation in operation_mapping.items()
            )
        ):
            self._send_error(req_id, ERR_INVALID_PARAMS, "operation_mapping must explicitly map every source layer to CUT, VECTOR_ENGRAVE, SCORE, or IGNORE")
            return
        files = params.get("files")
        settings = params.get("settings")
        export_options = params.get("export", {"enabled": False})
        if not isinstance(files, list) or not files or len(files) > 200:
            self._send_error(req_id, ERR_INVALID_PARAMS, "files must contain between 1 and 200 DXF entries")
            return
        if not isinstance(settings, dict) or not isinstance(export_options, dict):
            self._send_error(req_id, ERR_INVALID_PARAMS, "settings and export must be objects")
            return
        setting_fields = {
            "sheet_width_mm", "sheet_height_mm", "edge_margin_mm",
            "spacing_mm", "rotation_step_degrees", "tolerance_mm",
            "max_candidates_per_part", "max_optimization_strategies",
        }
        if set(settings) - setting_fields:
            self._send_error(req_id, ERR_INVALID_PARAMS, "settings contains unsupported fields")
            return
        required = {"sheet_width_mm", "sheet_height_mm", "edge_margin_mm", "spacing_mm", "rotation_step_degrees", "tolerance_mm"}
        if not required.issubset(settings):
            self._send_error(req_id, ERR_INVALID_PARAMS, "settings is missing required dimensions or tolerances")
            return
        for key, value in settings.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                self._send_error(req_id, ERR_INVALID_PARAMS, f"settings.{key} must be numeric")
                return
        if "max_optimization_strategies" in settings and (
            isinstance(settings["max_optimization_strategies"], bool)
            or not isinstance(settings["max_optimization_strategies"], int)
            or not 1 <= settings["max_optimization_strategies"] <= 9
        ):
            self._send_error(req_id, ERR_INVALID_PARAMS, "max_optimization_strategies must be an integer between 1 and 9")
            return
        if "max_candidates_per_part" in settings and (
            isinstance(settings["max_candidates_per_part"], bool)
            or not isinstance(settings["max_candidates_per_part"], int)
        ):
            self._send_error(req_id, ERR_INVALID_PARAMS, "max_candidates_per_part must be an integer")
            return
        if set(export_options) - {"enabled", "output_directory", "job_name", "mode", "standard_layer_map"}:
            self._send_error(req_id, ERR_INVALID_PARAMS, "export contains unsupported fields")
            return
        if not isinstance(export_options.get("enabled", False), bool):
            self._send_error(req_id, ERR_INVALID_PARAMS, "export.enabled must be boolean")
            return
        if export_options.get("enabled"):
            if not isinstance(export_options.get("output_directory"), str) or not export_options["output_directory"].strip():
                self._send_error(req_id, ERR_INVALID_PARAMS, "export.output_directory is required")
                return
            if not isinstance(export_options.get("job_name"), str) or not export_options["job_name"].strip():
                self._send_error(req_id, ERR_INVALID_PARAMS, "export.job_name is required")
                return
        normalized_files = []
        for index, item in enumerate(files):
            if not isinstance(item, dict) or set(item) - {"file_path", "quantity", "unit_override_code"}:
                self._send_error(req_id, ERR_INVALID_PARAMS, f"files[{index}] contains unsupported fields")
                return
            file_path = item.get("file_path")
            quantity = item.get("quantity", 1)
            unit_code = item.get("unit_override_code")
            if not isinstance(file_path, str) or not file_path.strip():
                self._send_error(req_id, ERR_INVALID_PARAMS, f"files[{index}].file_path is required")
                return
            if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= 10000:
                self._send_error(req_id, ERR_INVALID_PARAMS, f"files[{index}].quantity must be in [1, 10000]")
                return
            if unit_code is not None and (isinstance(unit_code, bool) or not isinstance(unit_code, int)):
                self._send_error(req_id, ERR_INVALID_PARAMS, f"files[{index}].unit_override_code must be an integer")
                return
            try:
                source_path = Path(file_path)
                if not source_path.is_file():
                    self._send_error(req_id, ERR_INVALID_PARAMS, f"files[{index}].file_path is not an existing file")
                    return
                if source_path.stat().st_size > 32 * 1024 * 1024:
                    self._send_error(req_id, ERR_INVALID_PARAMS, f"files[{index}] exceeds the 32 MiB per-file limit")
                    return
            except OSError as exc:
                self._send_error(req_id, ERR_INVALID_PARAMS, f"files[{index}] cannot be accessed: {exc}")
                return
            normalized_files.append((file_path, quantity, unit_code))
        if sum(Path(item[0]).stat().st_size for item in normalized_files) > 128 * 1024 * 1024:
            self._send_error(req_id, ERR_INVALID_PARAMS, "Combined DXF input size cannot exceed 128 MiB")
            return
        if self._jobs.active_count() >= MAX_ACTIVE_JOBS:
            self._send_error(req_id, ERR_SERVER_BUSY, f"Maximum number of active jobs reached ({MAX_ACTIVE_JOBS})")
            return

        job_id = str(uuid.uuid4())
        handle = self._jobs.register(job_id)
        self._send_result(req_id, {"job_id": job_id, "status": "accepted", "schema_version": "nesting-result-v1"})

        def notify(
            stage: str,
            percent: int,
            status: str = "running",
            message: str = "",
            snapshot: dict[str, Any] | None = None,
        ) -> None:
            payload = {
                "job_id": job_id, "job_type": "nesting", "stage": stage,
                "percent": max(0, min(100, int(percent))), "status": status,
                "message": message,
            }
            if snapshot is not None:
                payload["snapshot"] = snapshot
            self._send_notification("job.progress", payload)

        def finish_cancelled(message: str) -> None:
            notify("cancelled", 100, "cancelled", message)
            self._send_notification("job.result", {"job_id": job_id, "status": "cancelled"})

        def worker() -> None:
            try:
                imported_parts = []
                source_reports = []
                ignored_source_entities = []
                total_quantity = sum(item[1] for item in normalized_files)
                if total_quantity > 10000:
                    raise ValueError("Total requested quantity cannot exceed 10000 parts")
                for file_index, (file_path, quantity, unit_code) in enumerate(normalized_files):
                    if handle.is_cancelled():
                        finish_cancelled("Job cancelled during import")
                        return
                    notify("import", int(file_index / len(normalized_files) * 20), "running", f"Reading {Path(file_path).name}")
                    report = import_dxf_geometry(
                        file_path,
                        tolerance_mm=float(settings["tolerance_mm"]),
                        unit_override_code=unit_code,
                    )
                    if not report.ready_for_nesting:
                        raise ValueError(f"{report.file_name}: DXF import contains unsupported or invalid entities")
                    missing_layers = sorted({item.layer for item in report.paths} - set(operation_mapping))
                    if missing_layers:
                        raise ValueError(
                            f"{report.file_name}: operation mapping is missing layers: {', '.join(missing_layers)}"
                        )
                    grouped = group_closed_contours(report.paths, operation_mapping)
                    if not grouped.ready:
                        details = "; ".join(item.message for item in grouped.diagnostics[:8])
                        raise ValueError(f"{report.file_name}: contour grouping blocked nesting: {details}")
                    source_reports.append({
                        "file_name": report.file_name,
                        "unit_code": report.unit_code,
                        "unit_name": report.unit_name,
                        "source_entity_count": report.source_entity_count,
                        "expanded_entity_count": report.expanded_entity_count,
                        "rejected_entities": [
                            {"source_index": item.source_index, "source_handle": item.source_handle,
                             "entity_type": item.entity_type, "layer": item.layer,
                             "instance_path": list(item.instance_path), "reason": item.reason}
                            for item in report.rejected_entities
                        ],
                        "warnings": list(report.warnings),
                        "ignored_entities": [
                            {"source_index": item.source_index, "source_handle": item.source_handle,
                             "entity_type": item.entity_type, "source_layer": item.source_layer}
                            for item in grouped.ignored_paths
                        ],
                    })
                    if not grouped.parts:
                        raise ValueError(f"{report.file_name}: no closed CUT part contours were found")
                    ignored_source_entities.extend({
                        "file_name": report.file_name,
                        "source_index": item.source_index,
                        "source_handle": item.source_handle,
                        "source_layer": item.source_layer,
                        "entity_type": item.entity_type,
                    } for item in grouped.ignored_paths)
                    for _ in range(quantity):
                        imported_parts.extend(grouped.parts)
                    if len(imported_parts) > 10000:
                        raise ValueError("Expanded part count cannot exceed 10000")
                if handle.is_cancelled():
                    finish_cancelled("Job cancelled before placement")
                    return
                notify("placement", 30, "running", f"Placing {len(imported_parts)} parts")
                kwargs = {
                    "sheet_width_mm": float(settings["sheet_width_mm"]),
                    "sheet_height_mm": float(settings["sheet_height_mm"]),
                    "edge_margin_mm": float(settings["edge_margin_mm"]),
                    "spacing_mm": float(settings["spacing_mm"]),
                    "rotation_step_degrees": float(settings["rotation_step_degrees"]),
                }
                if "max_candidates_per_part" in settings:
                    kwargs["max_candidates_per_part"] = settings["max_candidates_per_part"]
                if "max_optimization_strategies" in settings:
                    kwargs["max_optimization_strategies"] = settings["max_optimization_strategies"]

                last_progress_percent = [30]

                def placement_progress(index: int, total: int) -> None:
                    percent = 30 + int((index / max(total, 1)) * 50)
                    last_progress_percent[0] = max(last_progress_percent[0], percent)
                    notify("optimization", last_progress_percent[0], "running", f"Comparing layout strategies: {index} of {total} part evaluations")

                last_snapshot_emit = [0.0]
                next_snapshot_sequence = [0]
                emitted_snapshots: dict[int, tuple[tuple[tuple[Any, ...], ...], int, int, int]] = {}

                def placement_snapshot(index: int, total: int, strategy: str, working_sheets: tuple[tuple[Any, ...], ...], candidate_evaluations: int) -> None:
                    # Batch real placement updates to keep IPC and WebView rendering responsive.
                    now = time.monotonic()
                    if now - last_snapshot_emit[0] < 0.25 and index < total:
                        return
                    last_snapshot_emit[0] = now
                    sheet_width = float(settings["sheet_width_mm"])
                    sheet_height = float(settings["sheet_height_mm"])
                    margin = float(settings["edge_margin_mm"])
                    usable_bounds = {
                        "min_x_mm": margin, "min_y_mm": margin,
                        "max_x_mm": sheet_width - margin, "max_y_mm": sheet_height - margin,
                    }
                    usable_area = max(0.0, (sheet_width - 2 * margin) * (sheet_height - 2 * margin))
                    snapshot_sheets = []
                    placed_count = 0
                    material_total = 0.0
                    snapshot_point_count = 0
                    for sheet_index, sheet_placements in enumerate(working_sheets):
                        parts = []
                        material_area = 0.0
                        for placed in sheet_placements:
                            snapshot_point_count += len(placed.outer_points) + sum(len(void) for void in placed.internal_voids) + sum(len(operation.points) for operation in placed.operation_paths)
                            if snapshot_point_count > MAX_NESTING_PREVIEW_POINTS:
                                raise ValueError(f"Live preview geometry exceeds the {MAX_NESTING_PREVIEW_POINTS} point RPC limit; increase curve tolerance and retry")
                            source = placed.source_part
                            material_area += max(0.0, source.outer.area_mm2 - sum(v.area_mm2 for v in source.internal_voids))
                            parts.append({
                                "source_file_name": source.outer.source_file_name,
                                "source_entity_handle": source.outer.source_handle,
                                "source_layer": source.outer.source_layer,
                                "source_index": source.outer.source_index,
                                "rotation_degrees": placed.rotation_degrees,
                                "offset_x_mm": placed.offset_x_mm,
                                "offset_y_mm": placed.offset_y_mm,
                                "bounds_mm": list(placed.bounds_mm),
                                "outer_points": [{"x_mm": point.x_mm, "y_mm": point.y_mm} for point in placed.outer_points],
                                "internal_voids": [
                                    [{"x_mm": point.x_mm, "y_mm": point.y_mm} for point in contour]
                                    for contour in placed.internal_voids
                                ],
                                "operation_paths": [
                                    {"operation": operation.operation, "source_layer": operation.source_layer,
                                     "source_entity_handle": operation.source_handle, "closed": operation.closed,
                                     "points": [{"x_mm": point.x_mm, "y_mm": point.y_mm} for point in operation.points]}
                                    for operation in placed.operation_paths
                                ],
                            })
                        placed_count += len(parts)
                        material_total += material_area
                        waste = max(0.0, usable_area - material_area)
                        snapshot_sheets.append({
                            "sheet_index": sheet_index,
                            "usable_bounds": usable_bounds,
                            "usable_area_mm2": usable_area,
                            "material_area_mm2": material_area,
                            "waste_area_mm2": waste,
                            "waste_percent": (waste / usable_area * 100.0) if usable_area else 0.0,
                            "parts": parts,
                        })
                    # Keep a bounded history keyed by the exact sequence exposed
                    # to the UI, so accepting an older visible frame cannot silently
                    # freeze a newer frame that has not yet been displayed.
                    next_snapshot_sequence[0] += 1
                    sequence = next_snapshot_sequence[0]
                    emitted_snapshots[sequence] = (
                        tuple(tuple(sheet) for sheet in working_sheets),
                        placed_count,
                        total,
                        candidate_evaluations,
                    )
                    if len(emitted_snapshots) > 16:
                        emitted_snapshots.pop(next(iter(emitted_snapshots)))
                    notify(
                        "live_placement",
                        last_progress_percent[0],
                        "running",
                        f"{strategy}: {placed_count} parts placed across {len(snapshot_sheets)} sheets",
                        {
                            "sequence": sequence,
                            "strategy": strategy,
                            "placed_part_count": placed_count,
                            "total_part_count": total,
                            "candidate_evaluations": candidate_evaluations,
                            "sheet_count": len(snapshot_sheets),
                            "material_area_mm2": material_total,
                            "sheets": snapshot_sheets,
                        },
                    )

                def check_placement_stop() -> bool:
                    if handle.is_accepted():
                        sequence = handle.get_accepted_snapshot_sequence()
                        accepted_record = emitted_snapshots.get(sequence) if sequence is not None else None
                        if accepted_record is None:
                            raise ValueError("The selected live snapshot has expired; accept the newest visible layout.")
                        accepted_sheets, placed_count, total_count, candidate_evaluations = accepted_record
                        if placed_count != total_count or total_count != len(imported_parts):
                            raise ValueError("Only a fully placed live snapshot can be accepted.")
                        raise NestingAcceptedError(accepted_sheets, candidate_evaluations)
                    return handle.is_cancelled()

                accepted_by_user = False
                result = None
                handle.enable_acceptance()
                try:
                    result = nest_parts_optimized(
                        imported_parts,
                        cancel_check=check_placement_stop,
                        progress_callback=placement_progress,
                        placement_snapshot_callback=placement_snapshot,
                        **kwargs,
                    )
                    # Keep the final complete snapshot actionable briefly after the
                    # optimizer returns. The WebView receives progress notifications
                    # over IPC and polls them asynchronously; without this grace
                    # period a fast job can close acceptance before the operator can
                    # render and click the last valid snapshot.
                    has_complete_snapshot = any(
                        record[1] == record[2] == len(imported_parts)
                        for record in emitted_snapshots.values()
                    )
                    if has_complete_snapshot and not handle.is_accepted() and not handle.is_cancelled():
                        # Poll cancellation as well as acceptance so a cancel
                        # request is not held behind the final UI grace period.
                        acceptance_deadline = time.monotonic() + 5.0
                        while not handle.is_accepted() and not handle.is_cancelled():
                            remaining = acceptance_deadline - time.monotonic()
                            if remaining <= 0:
                                break
                            handle.accept_event.wait(timeout=min(0.05, remaining))
                except NestingAcceptedError as accepted:
                    result = build_result_from_accepted_snapshot(
                        accepted.sheets,
                        sheet_width_mm=kwargs["sheet_width_mm"],
                        sheet_height_mm=kwargs["sheet_height_mm"],
                        edge_margin_mm=kwargs["edge_margin_mm"],
                        spacing_mm=kwargs["spacing_mm"],
                        candidate_evaluations=accepted.candidate_evaluations,
                    )
                    accepted_by_user = True
                finally:
                    # Close acceptance atomically with reading the accepted sequence.
                    accepted_sequence = handle.close_acceptance_and_get_sequence()

                if not accepted_by_user and accepted_sequence is not None:
                    accepted_record = emitted_snapshots.get(accepted_sequence)
                    if accepted_record is None:
                        raise ValueError(
                            "The selected live snapshot has expired; accept the newest visible layout."
                        )
                    accepted_sheets, placed_count, total_count, candidate_evaluations = accepted_record
                    if placed_count != total_count or total_count != len(imported_parts):
                        raise ValueError("Only a fully placed live snapshot can be accepted.")
                    result = build_result_from_accepted_snapshot(
                        accepted_sheets,
                        sheet_width_mm=kwargs["sheet_width_mm"],
                        sheet_height_mm=kwargs["sheet_height_mm"],
                        edge_margin_mm=kwargs["edge_margin_mm"],
                        spacing_mm=kwargs["spacing_mm"],
                        candidate_evaluations=candidate_evaluations,
                    )
                    accepted_by_user = True
                if handle.is_cancelled():
                    finish_cancelled("Job cancelled after placement")
                    return
                preview_point_count = sum(
                    len(placed.outer_points) + sum(len(void) for void in placed.internal_voids)
                    + sum(len(operation.points) for operation in placed.operation_paths)
                    for sheet in result.sheets
                    for placed in sheet.placements
                )
                if preview_point_count > MAX_NESTING_PREVIEW_POINTS:
                    raise ValueError(
                        f"Preview geometry exceeds the {MAX_NESTING_PREVIEW_POINTS} point RPC limit; increase curve tolerance and retry"
                    )
                placements = []
                sheet_records = []
                for sheet in result.sheets:
                    parts = []
                    for placed in sheet.placements:
                        parts.append({
                            "source_file_name": placed.source_part.outer.source_file_name,
                            "source_entity_handle": placed.source_part.outer.source_handle,
                            "source_layer": placed.source_part.outer.source_layer,
                            "source_index": placed.source_part.outer.source_index,
                            "rotation_degrees": placed.rotation_degrees,
                            "offset_x_mm": placed.offset_x_mm,
                            "offset_y_mm": placed.offset_y_mm,
                            "bounds_mm": list(placed.bounds_mm),
                            "outer_points": [{"x_mm": point.x_mm, "y_mm": point.y_mm} for point in placed.outer_points],
                            "internal_voids": [
                                [{"x_mm": point.x_mm, "y_mm": point.y_mm} for point in contour]
                                for contour in placed.internal_voids
                            ],
                            "operation_paths": [
                                {"operation": operation.operation, "source_layer": operation.source_layer,
                                 "source_entity_handle": operation.source_handle, "closed": operation.closed,
                                 "points": [{"x_mm": point.x_mm, "y_mm": point.y_mm} for point in operation.points]}
                                for operation in placed.operation_paths
                            ],
                        })
                    sheet_records.append({
                        "sheet_index": sheet.sheet_index,
                        "usable_bounds": {
                            "min_x_mm": sheet.usable_bounds.min_x_mm,
                            "min_y_mm": sheet.usable_bounds.min_y_mm,
                            "max_x_mm": sheet.usable_bounds.max_x_mm,
                            "max_y_mm": sheet.usable_bounds.max_y_mm,
                        },
                        "usable_area_mm2": sheet.usable_area_mm2,
                        "material_area_mm2": sheet.material_area_mm2,
                        "waste_area_mm2": sheet.waste_area_mm2,
                        "waste_percent": (sheet.waste_area_mm2 / sheet.usable_area_mm2 * 100.0) if sheet.usable_area_mm2 else 0.0,
                        "parts": parts,
                    })
                export_report = None
                export_skipped_reason = None
                export_error = None
                if export_options.get("enabled") and result.complete:
                    notify("export", 90, "running", "Writing and verifying one DXF per sheet")
                    try:
                        export_report = export_nesting_result(
                            result,
                            export_options["output_directory"],
                            job_name=export_options["job_name"],
                            mode=export_options.get("mode", "preserve_source_layers_colors"),
                            standard_layer_map=export_options.get("standard_layer_map"),
                            cancel_check=handle.is_cancelled,
                            ignored_source_entities=ignored_source_entities,
                        )
                    except Exception as exc:
                        export_error = str(exc)
                        logger.exception("DXF export failed for nesting job %s", job_id)
                elif export_options.get("enabled"):
                    export_skipped_reason = "Export is disabled because one or more parts could not be placed or final validation failed."
                payload = {
                    "schema_version": "nesting-result-v1",
                    "complete": result.complete,
                    "accepted_snapshot": accepted_by_user,
                    "candidate_evaluations": result.candidate_evaluations,
                    "part_count": len(imported_parts),
                    "placed_part_count": sum(len(sheet.placements) for sheet in result.sheets),
                    "unplaced_parts": [
                        {"part_index": item.part_index, "code": item.code, "message": item.message}
                        for item in result.unplaced_parts
                    ],
                    "layout_diagnostics": [
                        {"sheet_index": item.sheet_index, "placement_index": item.placement_index,
                         "code": item.code, "message": item.message}
                        for item in result.layout_diagnostics
                    ],
                    "source_files": source_reports,
                    "sheets": sheet_records,
                    "export_skipped_reason": export_skipped_reason,
                    "export_error": export_error,
                    "export": None if export_report is None else {
                        "output_directory": export_report.output_directory,
                        "manifest_file": export_report.manifest_file,
                        "total_entities": export_report.total_entities,
                        "sheets": [
                            {"sheet_index": item.sheet_index, "file_name": item.file_name,
                             "entity_count": item.entity_count, "verified": item.verified}
                            for item in export_report.sheets
                        ],
                    },
                }
                notify("completed", 100, "completed" if result.complete else "incomplete",
                       "Operator-approved live layout frozen and revalidated" if accepted_by_user else "Nesting job finished")
                self._send_notification("job.result", {"job_id": job_id, "result": payload})
            except (NestingCancelledError, DxfExportCancelledError) as exc:
                finish_cancelled(str(exc))
            except Exception as exc:
                logger.exception("Nesting job %s failed", job_id)
                notify("failed", 100, "failed", str(exc))
                self._send_notification("job.result", {"job_id": job_id, "error": str(exc)})
            finally:
                self._jobs.finish(job_id)

        thread = threading.Thread(target=worker, name=f"nesting-{job_id[:8]}", daemon=True)
        self._workers = [item for item in self._workers if item.is_alive()]
        self._workers.append(thread)
        thread.start()

    def _start_demo_job(self, req_id: Any, params: dict[str, Any]) -> None:
        steps = params.get("steps", 5)
        step_delay_ms = params.get("step_delay_ms", 20)
        if isinstance(steps, bool) or not isinstance(steps, int) or steps < 1 or steps > 100:
            self._send_error(req_id, ERR_INVALID_PARAMS, "steps must be integer in [1, 100]")
            return
        if isinstance(step_delay_ms, bool) or not isinstance(step_delay_ms, int) or step_delay_ms < 0 or step_delay_ms > 2000:
            self._send_error(req_id, ERR_INVALID_PARAMS, "step_delay_ms must be integer in [0, 2000]")
            return

        if self._jobs.active_count() >= MAX_ACTIVE_JOBS:
            self._send_error(
                req_id,
                ERR_SERVER_BUSY,
                f"Maximum number of active jobs reached ({MAX_ACTIVE_JOBS})",
            )
            return

        job_id = str(uuid.uuid4())
        handle = self._jobs.register(job_id)
        self._send_result(req_id, {"job_id": job_id, "status": "accepted"})

        def _worker() -> None:
            try:
                for i in range(1, steps + 1):
                    if handle.is_cancelled():
                        self._send_notification(
                            "job.progress",
                            {
                                "job_id": job_id,
                                "stage": "phase0_demo",
                                "percent": int(((i - 1) / steps) * 100),
                                "status": "cancelled",
                                "message": "Job cancelled cooperatively",
                            },
                        )
                        return
                    time.sleep(step_delay_ms / 1000.0)
                    pct = int((i / steps) * 100)
                    self._send_notification(
                        "job.progress",
                        {
                            "job_id": job_id,
                            "stage": "phase0_demo",
                            "percent": pct,
                            "status": "completed" if i == steps else "running",
                            "message": f"Step {i} of {steps}",
                        },
                    )
            finally:
                self._jobs.finish(job_id)

        thread = threading.Thread(target=_worker, name=f"job-{job_id[:8]}", daemon=True)
        self._workers = [t for t in self._workers if t.is_alive()]
        self._workers.append(thread)
        thread.start()

    def _send_result(self, req_id: Any, result: dict[str, Any]) -> None:
        if req_id is None:
            return
        write_frame(
            self._writer,
            {"jsonrpc": "2.0", "id": req_id, "result": result},
            lock=self._write_lock,
        )

    def _send_error(self, req_id: Any, code: int, message: str) -> None:
        write_frame(
            self._writer,
            {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}},
            lock=self._write_lock,
        )

    def _send_notification(self, method: str, params: dict[str, Any]) -> None:
        write_frame(
            self._writer,
            {"jsonrpc": "2.0", "method": method, "params": params},
            lock=self._write_lock,
        )
