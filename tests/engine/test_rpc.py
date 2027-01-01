"""Phase 0 tests for the framed stdio JSON-RPC 2.0 Python sidecar.

Spawns the real lasercalc_engine module as a subprocess over OS pipes to verify
framing, ping invariants, progress streaming, cooperative cancellation, error
handling, and clean stderr/stdout separation.
"""
from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.rpc.framing import MAX_FRAME_BYTES, FrameError, read_frame, write_frame  # noqa: E402
from lasercalc_engine.rpc.jobs import JobRegistry  # noqa: E402



class JobRegistryTests(unittest.TestCase):
    def test_operator_acceptance_signals_only_the_requested_active_job(self) -> None:
        registry = JobRegistry()
        first = registry.register("first")
        second = registry.register("second")
        first.enable_acceptance()
        second.enable_acceptance()

        self.assertTrue(registry.accept("first", 12))
        self.assertTrue(first.is_accepted())
        self.assertFalse(second.is_accepted())
        self.assertFalse(registry.accept("missing", 12))
        registry.finish("first")
        self.assertFalse(registry.accept("first", 13))

    def test_acceptance_close_is_atomic_and_returns_last_accepted_snapshot(self) -> None:
        registry = JobRegistry()
        job = registry.register("race")
        job.enable_acceptance()
        self.assertTrue(registry.accept("race", 27))
        self.assertFalse(registry.accept("race", 28))
        self.assertEqual(job.close_acceptance_and_get_sequence(), 27)
        self.assertFalse(registry.accept("race", 28))
        self.assertEqual(job.close_acceptance_and_get_sequence(), 27)

    def test_close_without_acceptance_returns_none(self) -> None:
        registry = JobRegistry()
        job = registry.register("not-accepted")
        job.enable_acceptance()
        self.assertIsNone(job.close_acceptance_and_get_sequence())
        self.assertFalse(registry.accept("not-accepted", 1))

    def test_cancel_all_signals_every_active_job(self) -> None:
        registry = JobRegistry()
        first = registry.register("first")
        second = registry.register("second")

        registry.cancel_all()

        self.assertTrue(first.is_cancelled())
        self.assertTrue(second.is_cancelled())
        self.assertTrue(registry.cancel("first"))
        registry.finish("first")
        self.assertFalse(registry.cancel("first"))



class FramingUnitTests(unittest.TestCase):
    def test_round_trip_utf8_persian_payload(self) -> None:
        buf = io.BytesIO()
        sample = {"jsonrpc": "2.0", "id": 1, "params": {"note": "تست فریم با طول مشخص"}}
        write_frame(buf, sample)
        buf.seek(0)
        self.assertEqual(read_frame(buf), sample)

    def test_eof_returns_none(self) -> None:
        self.assertIsNone(read_frame(io.BytesIO(b"")))

    def test_zero_length_frame_rejected(self) -> None:
        with self.assertRaises(FrameError):
            read_frame(io.BytesIO(b"\x00\x00\x00\x00"))

    def test_truncated_payload_is_rejected(self) -> None:
        truncated = (4).to_bytes(4, "big") + b"{}"
        with self.assertRaises(FrameError):
            read_frame(io.BytesIO(truncated))

    def test_non_standard_json_numbers_are_rejected_on_read(self) -> None:
        for payload in (b'{"value":NaN}', b'{"value":Infinity}', b'{"value":-Infinity}'):
            with self.subTest(payload=payload):
                frame = len(payload).to_bytes(4, "big") + payload
                with self.assertRaises(FrameError):
                    read_frame(io.BytesIO(frame))

    def test_non_finite_numbers_are_rejected_on_write(self) -> None:
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(FrameError):
                    write_frame(io.BytesIO(), {"value": value})

    def test_invalid_json_frame_closes_server_without_parsing_following_bytes(self) -> None:
        proc = SidecarSubprocessTests()._spawn()
        try:
            assert proc.stdin and proc.stdout
            valid_ping = io.BytesIO()
            write_frame(valid_ping, {"jsonrpc": "2.0", "id": 78, "method": "engine.ping", "params": {}})
            malformed = b"{bad"
            proc.stdin.write(len(malformed).to_bytes(4, "big") + malformed)
            proc.stdin.write(valid_ping.getvalue())
            proc.stdin.flush()
            error = read_frame(proc.stdout)
            self.assertIsNotNone(error)
            assert error is not None
            self.assertIsNone(error.get("id"))
            self.assertEqual(error["error"]["code"], -32700)
            self.assertEqual(proc.wait(timeout=5), 0)
            self.assertIsNone(read_frame(proc.stdout))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    stream.close()

    def test_oversized_frame_closes_server_without_parsing_following_bytes(self) -> None:
        proc = SidecarSubprocessTests()._spawn()
        try:
            assert proc.stdin and proc.stdout
            valid_ping = io.BytesIO()
            write_frame(valid_ping, {"jsonrpc": "2.0", "id": 77, "method": "engine.ping", "params": {}})
            proc.stdin.write((MAX_FRAME_BYTES + 1).to_bytes(4, "big"))
            proc.stdin.write(valid_ping.getvalue())
            proc.stdin.flush()
            error = read_frame(proc.stdout)
            self.assertIsNotNone(error)
            assert error is not None
            self.assertIsNone(error.get("id"))
            self.assertEqual(error["error"]["code"], -32700)
            self.assertEqual(proc.wait(timeout=5), 0)
            self.assertIsNone(read_frame(proc.stdout))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    stream.close()


class SidecarSubprocessTests(unittest.TestCase):
    def _spawn(self) -> subprocess.Popen[bytes]:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "engine")
        return subprocess.Popen(
            [sys.executable, "-m", "lasercalc_engine"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )

    def test_rpc_rejects_falsey_non_object_params_and_boolean_job_limits(self) -> None:
        proc = self._spawn()
        try:
            assert proc.stdin and proc.stdout
            for request_id, invalid_params in enumerate(([], False, 0, ""), start=100):
                write_frame(
                    proc.stdin,
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "method": "engine.ping",
                        "params": invalid_params,
                    },
                )
                response = read_frame(proc.stdout)
                assert response is not None
                self.assertEqual(response["id"], request_id)
                self.assertEqual(response["error"]["code"], -32602)

            invalid_jobs = (
                {"steps": True},
                {"step_delay_ms": False},
            )
            for request_id, params in enumerate(invalid_jobs, start=110):
                write_frame(
                    proc.stdin,
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "method": "job.demo",
                        "params": params,
                    },
                )
                response = read_frame(proc.stdout)
                assert response is not None
                self.assertEqual(response["id"], request_id)
                self.assertEqual(response["error"]["code"], -32602)

            write_frame(
                proc.stdin,
                {"jsonrpc": "2.0", "id": 120, "method": "engine.shutdown", "params": {}},
            )
            shutdown = read_frame(proc.stdout)
            assert shutdown is not None
            self.assertTrue(shutdown["result"]["shutting_down"])
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=5), 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    stream.close()

    def test_dxf_rpc_validation_errors_are_structured_and_server_remains_usable(self) -> None:
        proc = self._spawn()
        try:
            assert proc.stdin and proc.stdout
            invalid_requests = (
                ("dxf.analyze", {"file_path": "/definitely/missing/lasercalc-test.dxf"}),
                ("dxf.preview", {"file_path": "sample.dxf", "unit_override_code": True}),
                ("dxf.analyze", {"file_path": "sample.dxf", "layer_mapping": {"0": False}}),
                (
                    "dxf.analyze",
                    {
                        "file_path": "sample.dxf",
                        "layer_mapping": {},
                        "vector_machine_profile": {
                            "operation_speeds_mm_per_min": {"cut": True},
                            "acceleration_mm_per_s2": 1000,
                        },
                    },
                ),
            )
            for request_id, (method, params) in enumerate(invalid_requests, start=130):
                write_frame(
                    proc.stdin,
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "method": method,
                        "params": params,
                    },
                )
                response = read_frame(proc.stdout)
                assert response is not None
                self.assertEqual(response["id"], request_id)
                self.assertEqual(response["error"]["code"], -32602)

            write_frame(
                proc.stdin,
                {"jsonrpc": "2.0", "id": 140, "method": "engine.ping", "params": {}},
            )
            ping = read_frame(proc.stdout)
            assert ping is not None
            self.assertEqual(ping["id"], 140)
            self.assertIn("dxf.analyze", ping["result"]["capabilities"])

            write_frame(
                proc.stdin,
                {"jsonrpc": "2.0", "id": 141, "method": "engine.shutdown", "params": {}},
            )
            shutdown = read_frame(proc.stdout)
            assert shutdown is not None
            self.assertTrue(shutdown["result"]["shutting_down"])
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=5), 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    stream.close()

    def test_limits_concurrent_jobs_and_cancels_them_on_shutdown(self) -> None:
        proc = self._spawn()
        try:
            assert proc.stdin and proc.stdout
            for request_id in range(100, 109):
                write_frame(
                    proc.stdin,
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "method": "job.demo",
                        "params": {"steps": 100, "step_delay_ms": 2000},
                    },
                )

            responses = {}
            while len(responses) < 9:
                frame = read_frame(proc.stdout)
                self.assertIsNotNone(frame)
                assert frame is not None
                if "id" in frame:
                    responses[frame["id"]] = frame

            self.assertEqual(len(responses[100].get("result", {}).get("job_id", "")), 36)
            self.assertEqual(responses[108]["error"]["code"], -32000)
            self.assertIn("Maximum number of active jobs", responses[108]["error"]["message"])

            write_frame(
                proc.stdin,
                {"jsonrpc": "2.0", "id": 109, "method": "engine.shutdown", "params": {}},
            )
            shutdown = read_frame(proc.stdout)
            self.assertEqual(shutdown["id"], 109)
            self.assertTrue(shutdown["result"]["shutting_down"])
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=3), 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    stream.close()

    def test_ping_progress_cancel_and_clean_shutdown(self) -> None:
        proc = self._spawn()
        try:
            assert proc.stdin and proc.stdout and proc.stderr

            # 1. Ping invariant: financial_math_enabled MUST be False
            write_frame(proc.stdin, {"jsonrpc": "2.0", "id": 1, "method": "engine.ping", "params": {}})
            ping = read_frame(proc.stdout)
            self.assertIsNotNone(ping)
            assert ping is not None
            self.assertEqual(ping["id"], 1)
            self.assertFalse(ping["result"]["financial_math_enabled"])
            self.assertEqual(ping["result"]["protocol_version"], "1.0")
            self.assertIn("dxf.analyze", ping["result"]["capabilities"])
            self.assertIn("dxf.preview", ping["result"]["capabilities"])
            self.assertIn("raster.estimate", ping["result"]["capabilities"])
            self.assertIn("nesting.run", ping["result"]["capabilities"])
            self.assertIn("nesting.accept", ping["result"]["capabilities"])

            # 2. DXF analysis returns a compact summary without per-entity payloads.
            import ezdxf

            with tempfile.TemporaryDirectory() as tmp:
                dxf_path = Path(tmp) / "rpc-sample.dxf"
                drawing = ezdxf.new("R2013")
                drawing.header["$INSUNITS"] = 4
                drawing.modelspace().add_line((0, 0), (3, 4))
                drawing.saveas(dxf_path)

                write_frame(
                    proc.stdin,
                    {
                        "jsonrpc": "2.0",
                        "id": 7,
                        "method": "dxf.analyze",
                        "params": {"file_path": str(dxf_path)},
                    },
                )
                dxf_response = read_frame(proc.stdout)
                assert dxf_response is not None
                self.assertEqual(dxf_response["id"], 7)
                self.assertEqual(dxf_response["result"]["analysis_version"], "dxf-analysis-v1")
                self.assertEqual(dxf_response["result"]["dxf_version"], "AC1027")
                self.assertEqual(dxf_response["result"]["measured_path_count"], 1)
                self.assertAlmostEqual(dxf_response["result"]["total_length_mm"], 5.0)
                self.assertNotIn("measurements", dxf_response["result"])


                # The dedicated preview RPC returns bounded flattened geometry, not raw DXF data.
                write_frame(
                    proc.stdin,
                    {
                        "jsonrpc": "2.0",
                        "id": 12,
                        "method": "dxf.preview",
                        "params": {"file_path": str(dxf_path)},
                    },
                )
                preview_response = read_frame(proc.stdout)
                assert preview_response is not None
                self.assertEqual(preview_response["id"], 12)
                preview = preview_response["result"]
                self.assertEqual(preview["preview_version"], "dxf-preview-v1")
                self.assertEqual(preview["coordinate_space"], "WCS_XY")
                self.assertEqual(preview["path_count"], 1)
                self.assertEqual(preview["point_count"], 2)
                self.assertEqual(preview["paths"][0]["points"], [[0.0, 0.0], [3.0, 4.0]])

                write_frame(
                    proc.stdin,
                    {
                        "jsonrpc": "2.0",
                        "id": 9,
                        "method": "dxf.analyze",
                        "params": {
                            "file_path": str(dxf_path),
                            "layer_mapping": {"0": "cut"},
                        },
                    },
                )
                mapped_response = read_frame(proc.stdout)
                assert mapped_response is not None
                self.assertEqual(mapped_response["id"], 9)
                operation_summary = mapped_response["result"]["operation_summary"]
                self.assertEqual(operation_summary["assigned_layers"], ["0"])
                self.assertEqual(operation_summary["unassigned_layers"], [])
                self.assertEqual(operation_summary["by_operation"][0]["operation"], "cut")
                self.assertAlmostEqual(
                    operation_summary["by_operation"][0]["total_length_mm"],
                    5.0,
                )

                write_frame(
                    proc.stdin,
                    {
                        "jsonrpc": "2.0",
                        "id": 10,
                        "method": "dxf.analyze",
                        "params": {
                            "file_path": str(dxf_path),
                            "layer_mapping": {"0": "cut"},
                            "vector_machine_profile": {
                                "operation_speeds_mm_per_min": {"cut": 6000},
                                "acceleration_mm_per_s2": 1000,
                                "pierce_delay_seconds": {"cut": 0.5},
                                "pass_counts": {"cut": 2},
                                "path_start_overhead_seconds": 0.1,
                                "calibration_factor": 1.0,
                                "operation_calibration_factors": {"cut": 2.0},
                            },
                        },
                    },
                )
                timed_response = read_frame(proc.stdout)
                assert timed_response is not None
                self.assertEqual(timed_response["id"], 10)
                self.assertAlmostEqual(
                    timed_response["result"]["vector_time_estimate"]["total_estimated_seconds"],
                    1.765685424949238,
                )

                write_frame(
                    proc.stdin,
                    {
                        "jsonrpc": "2.0",
                        "id": 11,
                        "method": "raster.estimate",
                        "params": {
                            "job": {
                                "width_pixels": 1000,
                                "height_pixels": 10,
                                "dpi_x": 254,
                                "dpi_y": 254,
                            },
                            "profile": {
                                "scan_speed_mm_per_min": 6000,
                                "rapid_speed_mm_per_min": 12000,
                                "acceleration_mm_per_s2": 1000,
                                "overscan_mm": 10,
                                "bidirectional": True,
                                "pass_count": 1,
                                "line_start_overhead_seconds": 0.05,
                                "calibration_factor": 1.0,
                            },
                        },
                    },
                )
                raster_response = read_frame(proc.stdout)
                assert raster_response is not None
                self.assertEqual(raster_response["id"], 11)
                self.assertAlmostEqual(
                    raster_response["result"]["total_estimated_seconds"],
                    13.68,
                )

            write_frame(
                proc.stdin,
                {"jsonrpc": "2.0", "id": 8, "method": "dxf.analyze", "params": {}},
            )
            invalid_dxf = read_frame(proc.stdout)
            assert invalid_dxf is not None
            self.assertEqual(invalid_dxf["id"], 8)
            self.assertEqual(invalid_dxf["error"]["code"], -32602)

            # 3. Demo job completes with progress notifications
            write_frame(
                proc.stdin,
                {"jsonrpc": "2.0", "id": 2, "method": "job.demo", "params": {"steps": 3, "step_delay_ms": 5}},
            )
            accepted = read_frame(proc.stdout)
            assert accepted is not None
            job_id = accepted["result"]["job_id"]
            events = []
            while True:
                ev = read_frame(proc.stdout)
                assert ev is not None
                events.append(ev)
                if ev["params"]["status"] == "completed":
                    break
            self.assertEqual(len(events), 3)
            self.assertEqual(events[-1]["params"]["job_id"], job_id)
            self.assertEqual(events[-1]["params"]["percent"], 100)

            # 3. Cooperative cancellation stops an active job cleanly
            write_frame(
                proc.stdin,
                {"jsonrpc": "2.0", "id": 3, "method": "job.demo", "params": {"steps": 40, "step_delay_ms": 30}},
            )
            accepted_cancel = read_frame(proc.stdout)
            assert accepted_cancel is not None
            cancel_job_id = accepted_cancel["result"]["job_id"]
            write_frame(
                proc.stdin,
                {"jsonrpc": "2.0", "id": 4, "method": "job.cancel", "params": {"job_id": cancel_job_id}},
            )
            saw_cancel_ack = False
            saw_cancelled_event = False
            while not (saw_cancel_ack and saw_cancelled_event):
                frame = read_frame(proc.stdout)
                assert frame is not None
                if frame.get("id") == 4:
                    self.assertTrue(frame["result"]["cancelled"])
                    saw_cancel_ack = True
                elif frame.get("method") == "job.progress" and frame["params"]["status"] == "cancelled":
                    saw_cancelled_event = True

            # 4. Unknown method returns structured JSON-RPC error
            write_frame(proc.stdin, {"jsonrpc": "2.0", "id": 5, "method": "finance.quote", "params": {}})
            err_resp = read_frame(proc.stdout)
            assert err_resp is not None
            self.assertEqual(err_resp["error"]["code"], -32601)

            # 5. Clean shutdown exits 0 and logs stayed strictly on stderr
            write_frame(proc.stdin, {"jsonrpc": "2.0", "id": 6, "method": "engine.shutdown", "params": {}})
            shutdown = read_frame(proc.stdout)
            assert shutdown is not None
            self.assertTrue(shutdown["result"]["shutting_down"])
            proc.stdin.close()
            code = proc.wait(timeout=5)
            stderr_output = proc.stderr.read().decode("utf-8", errors="replace")
            self.assertEqual(code, 0)
            self.assertIn("sidecar started", stderr_output)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    stream.close()


    def test_nesting_rpc_runs_multiple_dxf_inputs_and_exports_verified_sheets(self) -> None:
        proc = self._spawn()
        try:
            assert proc.stdin and proc.stdout
            import ezdxf

            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                first = root / "first.dxf"
                second = root / "second.dxf"
                for path, offset in ((first, 0), (second, 0)):
                    drawing = ezdxf.new("R2013")
                    drawing.header["$INSUNITS"] = 4
                    drawing.modelspace().add_lwpolyline(
                        [(offset, 0), (offset + 10, 0), (offset + 10, 10), (offset, 10)],
                        close=True,
                        dxfattribs={"layer": "CUT"},
                    )
                    drawing.saveas(path)

                request = {
                    "schema_version": "nesting-rpc-v1",
                    "operation_mapping": {"CUT": "CUT"},
                    "files": [
                        {"file_path": str(first), "quantity": 2},
                        {"file_path": str(second), "quantity": 1},
                    ],
                    "settings": {
                        "sheet_width_mm": 12,
                        "sheet_height_mm": 12,
                        "edge_margin_mm": 1,
                        "spacing_mm": 0.1,
                        "rotation_step_degrees": 90,
                        "tolerance_mm": 0.05,
                    },
                    "export": {
                        "enabled": True,
                        "output_directory": str(root / "out"),
                        "job_name": "rpc_nesting",
                        "mode": "preserve_source_layers_colors",
                    },
                }
                write_frame(proc.stdin, {
                    "jsonrpc": "2.0", "id": 201,
                    "method": "nesting.run", "params": request,
                })
                accepted = read_frame(proc.stdout)
                self.assertIsNotNone(accepted)
                assert accepted is not None
                self.assertEqual(accepted["id"], 201)
                self.assertEqual(accepted["result"]["status"], "accepted")
                job_id = accepted["result"]["job_id"]

                result_frame = None
                progress = []
                while result_frame is None:
                    frame = read_frame(proc.stdout)
                    self.assertIsNotNone(frame)
                    assert frame is not None
                    if frame.get("method") == "job.progress" and frame.get("params", {}).get("job_id") == job_id:
                        progress.append(frame["params"])
                    if frame.get("method") == "job.result" and frame.get("params", {}).get("job_id") == job_id:
                        result_frame = frame["params"]

                self.assertNotIn("error", result_frame)
                result = result_frame["result"]
                self.assertEqual(result["schema_version"], "nesting-result-v1")
                self.assertTrue(result["complete"])
                self.assertEqual(result["part_count"], 3)
                self.assertEqual(result["placed_part_count"], 3)
                self.assertEqual(len(result["source_files"]), 2)
                self.assertTrue(progress)
                self.assertEqual(progress[-1]["status"], "completed")
                export = result["export"]
                self.assertEqual(len(export["sheets"]), 3)
                self.assertTrue(all(sheet["verified"] for sheet in export["sheets"]))
                output = root / "out"
                self.assertTrue((output / export["manifest_file"]).is_file())
                self.assertEqual(len(list(output.glob("*.dxf"))), 3)
                self.assertTrue(all((output / sheet["file_name"]).is_file() for sheet in export["sheets"]))

                write_frame(proc.stdin, {
                    "jsonrpc": "2.0", "id": 202,
                    "method": "engine.shutdown", "params": {},
                })
                shutdown = read_frame(proc.stdout)
                self.assertTrue(shutdown["result"]["shutting_down"])
                proc.stdin.close()
                self.assertEqual(proc.wait(timeout=5), 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    stream.close()

    def test_nesting_rpc_rejects_unknown_schema_and_fields(self) -> None:
        proc = self._spawn()
        try:
            assert proc.stdin and proc.stdout
            invalid = (
                {"schema_version": "nesting-rpc-v0", "files": [], "settings": {}},
                {"schema_version": "nesting-rpc-v1", "files": [], "settings": {}, "unexpected": True},
                {
                    "schema_version": "nesting-rpc-v1",
                    "files": [{"file_path": "x.dxf", "quantity": True}],
                    "settings": {
                        "sheet_width_mm": 600, "sheet_height_mm": 900,
                        "edge_margin_mm": 1, "spacing_mm": 0.1,
                        "rotation_step_degrees": 90, "tolerance_mm": 0.05,
                    },
                },
                {
                    "schema_version": "nesting-rpc-v1",
                    "operation_mapping": {},
                    "files": [{"file_path": "x.dxf", "quantity": 1}],
                    "settings": {
                        "sheet_width_mm": 600, "sheet_height_mm": 900,
                        "edge_margin_mm": 1, "spacing_mm": 0.1,
                        "rotation_step_degrees": 90, "tolerance_mm": 0.05,
                    },
                    "export": {"enabled": False},
                },
                {
                    "schema_version": "nesting-rpc-v1",
                    "operation_mapping": {"CUT": "CUT"},
                    "files": [{"file_path": "x.dxf", "quantity": 1}],
                    "settings": {
                        "sheet_width_mm": True, "sheet_height_mm": 900,
                        "edge_margin_mm": 1, "spacing_mm": 0.1,
                        "rotation_step_degrees": 90, "tolerance_mm": 0.05,
                    },
                    "export": {"enabled": False},
                },
            )
            for request_id, params in enumerate(invalid, start=210):
                write_frame(proc.stdin, {
                    "jsonrpc": "2.0", "id": request_id,
                    "method": "nesting.run", "params": params,
                })
                response = read_frame(proc.stdout)
                self.assertIsNotNone(response)
                assert response is not None
                self.assertEqual(response["id"], request_id)
                self.assertEqual(response["error"]["code"], -32602)
            write_frame(proc.stdin, {
                "jsonrpc": "2.0", "id": 220,
                "method": "engine.shutdown", "params": {},
            })
            read_frame(proc.stdout)
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=5), 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    stream.close()

if __name__ == "__main__":
    unittest.main()
