//! Real Rust-supervised Python sidecar subprocess integration tests.
//!
//! Covers:
//! - Actual `lasercalc_engine` `engine.ping` over anonymous stdin/stdout pipes
//! - Protocol version and `financial_math_enabled == false` invariant enforcement
//! - Packaged PyInstaller `--onedir` sidecar binary on Windows CI
//! - Single-instance PID reuse under sequential and concurrent callers
//! - Structured JSON-RPC errors (unknown method)
//! - Malformed frames, wrong jsonrpc version, and `financial_math_enabled == true` rejection
//! - Immediate wakeup on child crash (`os._exit`)
//! - RPC timeouts against unresponsive workers
//! - Forced termination fallback when graceful shutdown is ignored
//! - Child process termination when `SidecarSupervisor` is dropped
//! - Interleaved notifications handled without corrupting request/response matching

use lasercalc_desktop::sidecar::{
    SidecarError, SidecarLaunchSpec, SidecarSupervisor, EXPECTED_PROTOCOL_VERSION,
};
use serde_json::json;
use std::path::PathBuf;
use std::process::Command;
use std::sync::Arc;
use std::thread;
use std::time::{Duration, Instant};

fn repo_engine_dir() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .join("..")
        .join("..")
        .join("engine")
        .canonicalize()
        .expect("engine/ directory must exist relative to src-tauri")
}

fn write_simple_dxf_fixture(label: &str) -> (PathBuf, PathBuf) {
    let unique = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .expect("system clock must be after UNIX epoch")
        .as_nanos();
    let temp_dir = std::env::temp_dir().join(format!(
        "lasercalc-dxf-{label}-{}-{unique}",
        std::process::id()
    ));
    std::fs::create_dir_all(&temp_dir).expect("create DXF test directory");
    let dxf_path = temp_dir.join("simple-line.dxf");
    let dxf_fixture = r#"0
SECTION
2
HEADER
9
$ACADVER
1
AC1027
9
$INSUNITS
70
4
0
ENDSEC
0
SECTION
2
ENTITIES
0
LINE
5
10
100
0
10
0
20
0
30
0
11
3
21
4
31
0
0
ENDSEC
0
EOF
"#;
    std::fs::write(&dxf_path, dxf_fixture).expect("write DXF test fixture");
    (temp_dir, dxf_path)
}

fn find_python() -> PathBuf {
    let spec = SidecarLaunchSpec::dev_python(&repo_engine_dir());
    spec.program
}

fn python_script_supervisor(script: &str, rpc_timeout: Duration, shutdown_timeout: Duration) -> SidecarSupervisor {
    let spec = SidecarLaunchSpec::custom(
        find_python(),
        vec!["-u".to_string(), "-c".to_string(), script.to_string()],
    );
    SidecarSupervisor::with_timeouts(spec, rpc_timeout, shutdown_timeout)
}

fn is_pid_alive(pid: u32) -> bool {
    #[cfg(windows)]
    {
        let output = Command::new("tasklist")
            .args(["/FI", &format!("PID eq {pid}"), "/NH", "/FO", "CSV"])
            .output();
        match output {
            Ok(out) => {
                let text = String::from_utf8_lossy(&out.stdout);
                let needle = format!("\"{pid}\"");
                text.lines().any(|line| line.contains(&needle))
            }
            Err(_) => false,
        }
    }
    #[cfg(unix)]
    {
        Command::new("kill")
            .args(["-0", &pid.to_string()])
            .status()
            .map(|s| s.success())
            .unwrap_or(false)
    }
}

fn wait_until_pid_exits(pid: u32, timeout: Duration) -> bool {
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if !is_pid_alive(pid) {
            return true;
        }
        thread::sleep(Duration::from_millis(50));
    }
    !is_pid_alive(pid)
}

#[test]
fn real_python_sidecar_ping_stderr_separation_and_clean_shutdown() {
    let sup = SidecarSupervisor::new(SidecarLaunchSpec::dev_python(&repo_engine_dir()));

    let ping1 = sup.ping().expect("first engine.ping failed");
    assert_eq!(ping1.protocol_version, EXPECTED_PROTOCOL_VERSION);
    assert_eq!(ping1.engine_version, "0.1.0");
    assert!(!ping1.financial_math_enabled);
    assert!(ping1.capabilities.iter().any(|c| c == "engine.ping"));
    assert!(ping1.capabilities.iter().any(|c| c == "dxf.analyze"));

    assert!(ping1.capabilities.iter().any(|c| c == "dxf.analyze"));

    let (temp_dir, dxf_path) = write_simple_dxf_fixture("dev");
    let analysis = sup
        .analyze_dxf(dxf_path.to_string_lossy().into_owned(), None, None, None)
        .expect("dxf.analyze should return a valid compact analysis summary");
    assert_eq!(analysis["analysis_version"], "dxf-analysis-v1");
    assert_eq!(analysis["dxf_version"], "AC1027");
    assert_eq!(analysis["measured_path_count"], 1);
    assert_eq!(analysis["total_length_mm"].as_f64(), Some(5.0));
    assert!(analysis.get("measurements").is_none());

    let mapped_analysis = sup
        .analyze_dxf(
            dxf_path.to_string_lossy().into_owned(),
            None,
            Some(std::collections::HashMap::from([(
                "0".to_string(),
                "cut".to_string(),
            )])),
            Some(serde_json::json!({
                "operation_speeds_mm_per_min": { "cut": 6000 },
                "acceleration_mm_per_s2": 1000,
                "pierce_delay_seconds": { "cut": 0.5 },
                "pass_counts": { "cut": 2 },
                "path_start_overhead_seconds": 0.1,
                "calibration_factor": 1.0
            })),
        )
        .expect("dxf.analyze should apply explicit layer mapping");
    assert_eq!(
        mapped_analysis["operation_summary"]["by_operation"][0]["operation"],
        "cut"
    );
    assert_eq!(
        mapped_analysis["operation_summary"]["by_operation"][0]["total_length_mm"].as_f64(),
        Some(5.0)
    );
    assert!(
        mapped_analysis["vector_time_estimate"]["total_estimated_seconds"]
            .as_f64()
            .expect("vector estimate should be numeric")
            > 1.48
    );
    let raster_estimate = sup
        .estimate_raster_time(
            serde_json::json!({
                "width_pixels": 1000,
                "height_pixels": 10,
                "dpi_x": 254,
                "dpi_y": 254
            }),
            serde_json::json!({
                "scan_speed_mm_per_min": 6000,
                "rapid_speed_mm_per_min": 12000,
                "acceleration_mm_per_s2": 1000,
                "overscan_mm": 10,
                "bidirectional": true,
                "pass_count": 1,
                "line_start_overhead_seconds": 0.05,
                "calibration_factor": 1.0
            }),
        )
        .expect("raster.estimate should return a valid time summary");
    assert_eq!(
        raster_estimate["total_estimated_seconds"].as_f64(),
        Some(13.68)
    );
    std::fs::remove_dir_all(&temp_dir).expect("remove DXF test directory");

    let status1 = sup.status();
    assert!(status1.running);
    let pid1 = status1.pid.expect("running sidecar must report a PID");

    // Second ping must reuse the exact same sidecar process (single-instance invariant).
    let ping2 = sup.ping().expect("second engine.ping failed");
    assert_eq!(ping2.protocol_version, EXPECTED_PROTOCOL_VERSION);
    assert_eq!(sup.status().pid, Some(pid1));

    sup.shutdown();
    let status_after = sup.status();
    assert!(!status_after.running);
    assert!(
        wait_until_pid_exits(pid1, Duration::from_secs(5)),
        "sidecar PID {pid1} still alive after clean shutdown"
    );
    assert!(
        status_after
            .recent_stderr
            .iter()
            .any(|line| line.contains("sidecar started")),
        "expected startup log on stderr, got: {:?}",
        status_after.recent_stderr
    );
}

#[cfg(windows)]
#[test]
fn packaged_windows_sidecar_ping_and_shutdown() {
    let resource_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let spec = SidecarLaunchSpec::packaged(&resource_dir);
    assert!(
        spec.program.is_file(),
        "expected PyInstaller sidecar executable at {} before running Windows integration tests",
        spec.program.display()
    );

    let sup = SidecarSupervisor::new(spec);
    let ping = sup.ping().expect("packaged sidecar engine.ping failed");
    assert_eq!(ping.protocol_version, EXPECTED_PROTOCOL_VERSION);
    assert!(!ping.financial_math_enabled);
    assert!(ping.capabilities.iter().any(|c| c == "engine.ping"));
    assert!(ping.capabilities.iter().any(|c| c == "dxf.analyze"));

    let (temp_dir, dxf_path) = write_simple_dxf_fixture("packaged");
    let analysis = sup
        .analyze_dxf(dxf_path.to_string_lossy().into_owned(), None, None, None)
        .expect("packaged sidecar must analyze a DXF file");
    assert_eq!(analysis["analysis_version"], "dxf-analysis-v1");
    assert_eq!(analysis["measured_path_count"], 1);
    assert_eq!(analysis["total_length_mm"].as_f64(), Some(5.0));
    std::fs::remove_dir_all(&temp_dir).expect("remove packaged DXF test directory");

    let pid = sup.status().pid.expect("packaged sidecar PID missing");
    sup.shutdown();
    assert!(
        wait_until_pid_exits(pid, Duration::from_secs(5)),
        "packaged sidecar PID {pid} still alive after shutdown"
    );
}

#[test]
fn concurrent_pings_share_single_sidecar_instance() {
    let sup = Arc::new(SidecarSupervisor::new(SidecarLaunchSpec::dev_python(
        &repo_engine_dir(),
    )));

    let handles: Vec<_> = (0..4)
        .map(|_| {
            let s = Arc::clone(&sup);
            thread::spawn(move || {
                let res = s.ping().expect("concurrent ping failed");
                assert_eq!(res.protocol_version, EXPECTED_PROTOCOL_VERSION);
                assert!(!res.financial_math_enabled);
                s.status().pid.expect("pid should be set while running")
            })
        })
        .collect();

    let pids: Vec<u32> = handles
        .into_iter()
        .map(|h| h.join().expect("thread panicked"))
        .collect();

    let first_pid = pids[0];
    assert!(
        pids.iter().all(|&p| p == first_pid),
        "expected a single shared sidecar PID across concurrent calls, got {pids:?}"
    );

    sup.shutdown();
    assert!(wait_until_pid_exits(first_pid, Duration::from_secs(5)));
}

#[test]
fn unknown_method_returns_structured_rpc_error() {
    let sup = SidecarSupervisor::new(SidecarLaunchSpec::dev_python(&repo_engine_dir()));
    let err = sup
        .call("finance.quote", json!({}), Duration::from_secs(5))
        .expect_err("finance.quote must be rejected by Python sidecar");
    match err {
        SidecarError::Rpc { code, message, .. } => {
            assert_eq!(code, -32601);
            assert!(message.contains("Unknown method"), "unexpected message: {message}");
        }
        other => panic!("expected SidecarError::Rpc(-32601), got {other:?}"),
    }
    sup.shutdown();
}

#[test]
fn rejects_malformed_json_frame_and_wrong_protocol_version() {
    let garbage_script = r#"
import struct, sys
header = sys.stdin.buffer.read(4)
length = struct.unpack(">I", header)[0]
sys.stdin.buffer.read(length)
bad = b"{corrupt-json"
sys.stdout.buffer.write(struct.pack(">I", len(bad)) + bad)
sys.stdout.buffer.flush()
"#;
    let sup = python_script_supervisor(garbage_script, Duration::from_secs(5), Duration::from_secs(1));
    let err = sup
        .ping()
        .expect_err("malformed JSON frame must return an error");
    assert!(
        matches!(err, SidecarError::MalformedResponse(_)),
        "expected MalformedResponse, got {err:?}"
    );
    sup.shutdown();

    let wrong_version_script = r#"
import json, struct, sys
header = sys.stdin.buffer.read(4)
length = struct.unpack(">I", header)[0]
req = json.loads(sys.stdin.buffer.read(length).decode("utf-8"))
resp = json.dumps({"jsonrpc": "1.0", "id": req["id"], "result": {}}).encode("utf-8")
sys.stdout.buffer.write(struct.pack(">I", len(resp)) + resp)
sys.stdout.buffer.flush()
"#;
    let sup2 = python_script_supervisor(wrong_version_script, Duration::from_secs(5), Duration::from_secs(1));
    let err2 = sup2
        .ping()
        .expect_err("wrong jsonrpc version must return an error");
    assert!(
        matches!(err2, SidecarError::MalformedResponse(_)),
        "expected MalformedResponse, got {err2:?}"
    );
    sup2.shutdown();
}

#[test]
fn rejects_sidecar_claiming_financial_math_enabled() {
    let rogue_script = r#"
import json, struct, sys
header = sys.stdin.buffer.read(4)
length = struct.unpack(">I", header)[0]
req = json.loads(sys.stdin.buffer.read(length).decode("utf-8"))
resp = json.dumps({
    "jsonrpc": "2.0",
    "id": req["id"],
    "result": {
        "engine_version": "0.1.0",
        "protocol_version": "1.0",
        "python_version": "3.11.0",
        "capabilities": ["engine.ping"],
        "financial_math_enabled": True
    }
}).encode("utf-8")
sys.stdout.buffer.write(struct.pack(">I", len(resp)) + resp)
sys.stdout.buffer.flush()
"#;
    let sup = python_script_supervisor(rogue_script, Duration::from_secs(5), Duration::from_secs(1));
    let err = sup
        .ping()
        .expect_err("financial_math_enabled=true must be rejected by Rust");
    assert!(
        matches!(err, SidecarError::SecurityInvariantViolation(_)),
        "expected SecurityInvariantViolation, got {err:?}"
    );
    sup.shutdown();
}

#[test]
fn wakes_immediately_when_sidecar_crashes() {
    let crash_script = r#"
import os, struct, sys
header = sys.stdin.buffer.read(4)
length = struct.unpack(">I", header)[0]
sys.stdin.buffer.read(length)
os._exit(42)
"#;
    let sup = python_script_supervisor(crash_script, Duration::from_secs(5), Duration::from_secs(1));
    let start = Instant::now();
    let err = sup.ping().expect_err("crashed sidecar must return error");
    let elapsed = start.elapsed();

    assert!(
        matches!(err, SidecarError::ProcessExited(_)),
        "expected ProcessExited on crash, got {err:?}"
    );
    assert!(
        elapsed < Duration::from_secs(3),
        "crash detection should wake immediately, took {elapsed:?}"
    );
    sup.shutdown();
}

#[test]
fn enforces_rpc_timeout_and_terminates_stalled_worker() {
    let hang_script = r#"
import json, struct, sys, time
def read_request():
    header = sys.stdin.buffer.read(4)
    if not header:
        return None
    length = struct.unpack(">I", header)[0]
    return json.loads(sys.stdin.buffer.read(length).decode("utf-8"))
def write_response(request):
    payload = json.dumps({
        "jsonrpc": "2.0",
        "id": request["id"],
        "result": {
            "engine_version": "0.1.0",
            "protocol_version": "1.0",
            "python_version": "3.11.0",
            "capabilities": ["engine.ping"],
            "financial_math_enabled": False
        }
    }).encode("utf-8")
    sys.stdout.buffer.write(struct.pack(">I", len(payload)) + payload)
    sys.stdout.buffer.flush()
# Complete one request so the lazy supervisor has started and exposed its PID.
warmup = read_request()
if warmup is not None:
    write_response(warmup)
# Deliberately stall the next request to exercise timeout retirement.
request = read_request()
if request is not None:
    time.sleep(30)
"#;
    let sup = python_script_supervisor(
        hang_script,
        Duration::from_secs(2),
        Duration::from_millis(300),
    );

    // Sidecar startup is lazy: make one successful RPC before capturing its PID.
    sup.call("warmup", json!({}), Duration::from_secs(2))
        .expect("sidecar warmup request should succeed");
    let pid = sup.status().pid.expect("running sidecar PID missing after warmup");

    let start = Instant::now();
    let err = sup
        .call("engine.ping", json!({}), Duration::from_millis(250))
        .expect_err("stalled sidecar must time out");
    let elapsed = start.elapsed();

    assert!(
        matches!(err, SidecarError::Timeout { .. }),
        "expected Timeout error, got {err:?}"
    );
    assert!(
        elapsed < Duration::from_secs(3),
        "timeout fired too late: {elapsed:?}"
    );

    drop(sup);
    assert!(
        wait_until_pid_exits(pid, Duration::from_secs(5)),
        "stalled worker PID {pid} was not terminated on supervisor drop"
    );
}

#[test]
fn drop_terminates_real_python_sidecar_process() {
    let sup = SidecarSupervisor::new(SidecarLaunchSpec::dev_python(&repo_engine_dir()));
    let ping = sup.ping().expect("ping failed");
    assert!(!ping.financial_math_enabled);
    let pid = sup.status().pid.expect("running sidecar PID missing");
    assert!(is_pid_alive(pid), "expected PID {pid} to be alive before drop");

    drop(sup);
    assert!(
        wait_until_pid_exits(pid, Duration::from_secs(5)),
        "sidecar PID {pid} remained alive after supervisor drop"
    );
}

#[test]
fn ignores_interleaved_notifications_while_matching_response_id() {
    let notif_script = r#"
import json, struct, sys
def write_obj(obj):
    raw = json.dumps(obj).encode("utf-8")
    sys.stdout.buffer.write(struct.pack(">I", len(raw)) + raw)
    sys.stdout.buffer.flush()
header = sys.stdin.buffer.read(4)
length = struct.unpack(">I", header)[0]
req = json.loads(sys.stdin.buffer.read(length).decode("utf-8"))
write_obj({"jsonrpc": "2.0", "method": "job.progress", "params": {"percent": 25}})
write_obj({"jsonrpc": "2.0", "id": 99999, "result": {"wrong_id": True}})
write_obj({
    "jsonrpc": "2.0",
    "id": req["id"],
    "result": {
        "engine_version": "0.1.0",
        "protocol_version": "1.0",
        "python_version": "3.11.0",
        "capabilities": ["engine.ping"],
        "financial_math_enabled": False
    }
})
"#;
    let sup = python_script_supervisor(notif_script, Duration::from_secs(5), Duration::from_secs(1));
    let ping = sup
        .ping()
        .expect("should ignore notifications and mismatched IDs and return matching ping");
    assert_eq!(ping.protocol_version, "1.0");
    assert!(!ping.financial_math_enabled);
    sup.shutdown();
}

#[test]
fn forces_kill_when_worker_ignores_graceful_shutdown_and_eof() {
    let stubborn_script = r#"
import struct, sys, time
# Read first ping and reply, then ignore shutdown and EOF forever.
header = sys.stdin.buffer.read(4)
length = struct.unpack(">I", header)[0]
import json
req = json.loads(sys.stdin.buffer.read(length).decode("utf-8"))
resp = json.dumps({
    "jsonrpc": "2.0",
    "id": req["id"],
    "result": {
        "engine_version": "0.1.0",
        "protocol_version": "1.0",
        "python_version": "3.11.0",
        "capabilities": ["engine.ping"],
        "financial_math_enabled": False
    }
}).encode("utf-8")
sys.stdout.buffer.write(struct.pack(">I", len(resp)) + resp)
sys.stdout.buffer.flush()
time.sleep(30)
"#;
    let sup = python_script_supervisor(
        stubborn_script,
        Duration::from_secs(5),
        Duration::from_millis(300),
    );
    let _ = sup.ping().expect("initial ping failed");
    let pid = sup.status().pid.expect("stubborn worker PID missing");

    let start = Instant::now();
    sup.shutdown();
    let elapsed = start.elapsed();

    assert!(
        elapsed < Duration::from_secs(4),
        "forced shutdown took too long: {elapsed:?}"
    );
    assert!(
        wait_until_pid_exits(pid, Duration::from_secs(5)),
        "stubborn worker PID {pid} was not force-killed"
    );
}
