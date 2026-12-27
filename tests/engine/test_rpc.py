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
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from lasercalc_engine.rpc.framing import FrameError, read_frame, write_frame  # noqa: E402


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

            # 2. Demo job completes with progress notifications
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


if __name__ == "__main__":
    unittest.main()
