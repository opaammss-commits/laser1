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
from lasercalc_engine.dxf.metadata import DxfImportError
from lasercalc_engine.rpc.framing import FrameError, read_frame, write_frame
from lasercalc_engine.rpc.jobs import JobRegistry

logger = logging.getLogger(__name__)

# Standard JSON-RPC 2.0 error codes
ERR_PARSE = -32700
ERR_INVALID_REQUEST = -32600
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_PARAMS = -32602
ERR_INTERNAL = -32603

CAPABILITIES = [
    "engine.ping",
    "job.demo",
    "job.cancel",
    "dxf.analyze",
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
                logger.warning("Malformed incoming frame: %s", exc)
                self._send_error(None, ERR_PARSE, str(exc))
                continue
            if msg is None:
                logger.info("EOF received on stdin; shutting down cleanly")
                break
            self._dispatch(msg)

        for thread in self._workers:
            thread.join(timeout=2.0)
        return 0

    def _dispatch(self, msg: dict[str, Any]) -> None:
        if msg.get("jsonrpc") != "2.0":
            self._send_error(msg.get("id"), ERR_INVALID_REQUEST, "Expected jsonrpc '2.0'")
            return

        req_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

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
        except (DxfImportError, ValueError) as exc:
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
        self._send_result(req_id, result)

    def _start_demo_job(self, req_id: Any, params: dict[str, Any]) -> None:
        steps = params.get("steps", 5)
        step_delay_ms = params.get("step_delay_ms", 20)
        if not isinstance(steps, int) or steps < 1 or steps > 100:
            self._send_error(req_id, ERR_INVALID_PARAMS, "steps must be integer in [1, 100]")
            return
        if not isinstance(step_delay_ms, int) or step_delay_ms < 0 or step_delay_ms > 2000:
            self._send_error(req_id, ERR_INVALID_PARAMS, "step_delay_ms must be integer in [0, 2000]")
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
