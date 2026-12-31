//! Production Rust-to-Python sidecar supervisor using anonymous stdio pipes.
//!
//! Guarantees:
//! - At most one active sidecar process per `SidecarSupervisor`.
//! - Anonymous stdin/stdout pipes only (no TCP/HTTP listeners).
//! - Stdout reserved strictly for 4-byte length-prefixed JSON-RPC 2.0 frames.
//! - Stderr drained continuously into a bounded diagnostic ring buffer.
//! - Explicit request ID correlation, timeouts, malformed frame detection, and crash wakeups.
//! - Clean shutdown via `engine.shutdown` + stdin EOF, with forced `kill()` fallback.
//! - On Windows, mandatory Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) binding — failure
//!   to create or assign the Job Object kills the child and returns an error.
//! - Rust remains the single financial authority (`financial_math_enabled == false` enforced).

use super::{read_frame, write_frame, SidecarError, SidecarPingResult};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::{HashMap, VecDeque};
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{mpsc, Arc, Mutex};
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};

pub const EXPECTED_PROTOCOL_VERSION: &str = "1.0";
pub const DEFAULT_RPC_TIMEOUT: Duration = Duration::from_secs(10);
pub const DEFAULT_SHUTDOWN_TIMEOUT: Duration = Duration::from_secs(2);

const MAX_STDERR_LINES: usize = 128;
const MAX_STDERR_LINE_BYTES: usize = 8 * 1024;
const SHUTDOWN_POLL_INTERVAL: Duration = Duration::from_millis(20);

/// Environment variables stripped before launching Python so no DB or financial config leaks.
const STRIPPED_ENV_VARS: &[&str] = &[
    "DATABASE_URL",
    "SQLITE_PATH",
    "LASERCALC_DB_PATH",
    "LASERCALC_DB_KEY",
    "LASERCALC_DATA_ROOT",
];

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SidecarLaunchMode {
    Packaged,
    Development,
    Custom,
}

impl SidecarLaunchMode {
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Packaged => "packaged",
            Self::Development => "development",
            Self::Custom => "custom",
        }
    }
}

#[derive(Debug, Clone)]
pub struct SidecarLaunchSpec {
    pub mode: SidecarLaunchMode,
    pub program: PathBuf,
    pub args: Vec<String>,
    pub current_dir: Option<PathBuf>,
    pub extra_env: Vec<(String, String)>,
}

impl SidecarLaunchSpec {
    /// Packaged PyInstaller `--onedir` bundle under Tauri's `resource_dir`.
    pub fn packaged(resource_dir: &Path) -> Self {
        Self {
            mode: SidecarLaunchMode::Packaged,
            program: packaged_executable_path(resource_dir),
            args: Vec::new(),
            current_dir: None,
            extra_env: vec![
                ("PYTHONDONTWRITEBYTECODE".to_string(), "1".to_string()),
                ("PYTHONUNBUFFERED".to_string(), "1".to_string()),
            ],
        }
    }

    /// Development launch running `python -u -m lasercalc_engine` against `engine_dir`.
    pub fn dev_python(engine_dir: &Path) -> Self {
        let python = find_python_executable();
        Self::dev_python_with_executable(engine_dir, python)
    }

    pub fn dev_python_with_executable(engine_dir: &Path, python: PathBuf) -> Self {
        Self {
            mode: SidecarLaunchMode::Development,
            program: python,
            args: vec!["-u".to_string(), "-m".to_string(), "lasercalc_engine".to_string()],
            current_dir: Some(engine_dir.to_path_buf()),
            extra_env: vec![
                (
                    "PYTHONPATH".to_string(),
                    engine_dir.to_string_lossy().to_string(),
                ),
                ("PYTHONDONTWRITEBYTECODE".to_string(), "1".to_string()),
                ("PYTHONUNBUFFERED".to_string(), "1".to_string()),
            ],
        }
    }

    pub fn custom(program: PathBuf, args: Vec<String>) -> Self {
        Self {
            mode: SidecarLaunchMode::Custom,
            program,
            args,
            current_dir: None,
            extra_env: vec![
                ("PYTHONDONTWRITEBYTECODE".to_string(), "1".to_string()),
                ("PYTHONUNBUFFERED".to_string(), "1".to_string()),
            ],
        }
    }

    /// Resolve launch configuration for the desktop app.
    ///
    /// - Production (`not(debug_assertions)`): requires the packaged sidecar binary and never
    ///   falls back to system Python.
    /// - Development (`debug_assertions`): supports `LASERCALC_ENGINE_BIN`, then live `engine/`
    ///   source via Python, then packaged binary if present.
    pub fn resolve_for_app(resource_dir: Option<&Path>) -> Result<Self, SidecarError> {
        Self::resolve_with_mode(resource_dir, cfg!(debug_assertions))
    }

    pub fn resolve_with_mode(
        resource_dir: Option<&Path>,
        is_dev: bool,
    ) -> Result<Self, SidecarError> {
        if !is_dev {
            let dir = resource_dir.ok_or_else(|| {
                SidecarError::ExecutableNotFound("Tauri resource directory unavailable".to_string())
            })?;
            let spec = Self::packaged(dir);
            if spec.program.is_file() {
                return Ok(spec);
            }
            return Err(SidecarError::ExecutableNotFound(format!(
                "Packaged sidecar binary not found at {}",
                spec.program.display()
            )));
        }

        if let Some(custom_bin) = std::env::var_os("LASERCALC_ENGINE_BIN") {
            let path = PathBuf::from(custom_bin);
            if path.is_file() {
                return Ok(Self::custom(path, Vec::new()));
            }
            return Err(SidecarError::ExecutableNotFound(format!(
                "LASERCALC_ENGINE_BIN points to missing file: {}",
                path.display()
            )));
        }

        if let Some(engine_dir) = locate_dev_engine_dir() {
            return Ok(Self::dev_python(&engine_dir));
        }

        if let Some(dir) = resource_dir {
            let spec = Self::packaged(dir);
            if spec.program.is_file() {
                return Ok(spec);
            }
        }

        Err(SidecarError::ExecutableNotFound(
            "Neither development engine/ directory nor packaged sidecar binary was found"
                .to_string(),
        ))
    }
}

pub fn packaged_executable_path(resource_dir: &Path) -> PathBuf {
    let exe_name = if cfg!(windows) {
        "lasercalc-engine.exe"
    } else {
        "lasercalc-engine"
    };
    resource_dir
        .join("binaries")
        .join("lasercalc-engine")
        .join(exe_name)
}

fn find_python_executable() -> PathBuf {
    if let Some(explicit) = std::env::var_os("LASERCALC_PYTHON") {
        if !explicit.is_empty() {
            return PathBuf::from(explicit);
        }
    }

    #[cfg(windows)]
    let candidates = ["python.exe", "python"];
    #[cfg(not(windows))]
    let candidates = ["python3", "python"];

    if let Some(path_var) = std::env::var_os("PATH") {
        for dir in std::env::split_paths(&path_var) {
            for name in candidates {
                let candidate = dir.join(name);
                if candidate.is_file() {
                    return candidate;
                }
            }
        }
    }

    PathBuf::from(candidates[0])
}

fn locate_dev_engine_dir() -> Option<PathBuf> {
    let manifest_engine = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .join("..")
        .join("..")
        .join("engine");
    if is_valid_engine_dir(&manifest_engine) {
        return Some(manifest_engine.canonicalize().unwrap_or(manifest_engine));
    }

    if let Ok(cwd) = std::env::current_dir() {
        for ancestor in cwd.ancestors() {
            let candidate = ancestor.join("engine");
            if is_valid_engine_dir(&candidate) {
                return Some(candidate);
            }
        }
    }
    None
}

fn is_valid_engine_dir(path: &Path) -> bool {
    path.join("lasercalc_engine").join("__main__.py").is_file()
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SidecarStatus {
    pub running: bool,
    pub pid: Option<u32>,
    pub launch_mode: Option<String>,
    pub recent_stderr: Vec<String>,
}

/// Parsed JSON-RPC 2.0 incoming frame classification.
#[derive(Debug, PartialEq)]
pub enum ParsedRpcResponse {
    Result {
        id: u64,
        result: Value,
    },
    Error {
        id: u64,
        code: i64,
        message: String,
        data: Option<Value>,
    },
    Notification {
        method: String,
        params: Value,
    },
    /// Valid envelope addressed to an unknown or non-u64 request ID (safely ignored).
    IgnoredId,
    /// Protocol violation on a specific pending request ID.
    InvalidForId {
        id: u64,
        reason: String,
    },
    /// Protocol violation without a usable pending ID.
    MalformedEnvelope(String),
}

pub fn parse_rpc_response(frame: Value) -> ParsedRpcResponse {
    let Some(obj) = frame.as_object() else {
        return ParsedRpcResponse::MalformedEnvelope(
            "JSON-RPC frame must be an object".to_string(),
        );
    };

    let has_valid_version = obj.get("jsonrpc").and_then(Value::as_str) == Some("2.0");
    let raw_id = obj.get("id");
    let method = obj.get("method").and_then(Value::as_str);

    // Notification: has method string and no id (or null id)
    if let Some(m) = method {
        if raw_id.is_none() || raw_id == Some(&Value::Null) {
            if !has_valid_version || m.is_empty() {
                return ParsedRpcResponse::MalformedEnvelope(
                    "Invalid JSON-RPC 2.0 notification envelope".to_string(),
                );
            }
            let params = obj.get("params").cloned().unwrap_or_else(|| json!({}));
            return ParsedRpcResponse::Notification {
                method: m.to_string(),
                params,
            };
        }
    }

    let id = match raw_id {
        Some(Value::Number(n)) => match n.as_u64() {
            Some(id) => id,
            None => return ParsedRpcResponse::IgnoredId,
        },
        Some(Value::Null) | None => {
            if let Some(err_obj) = obj.get("error").and_then(Value::as_object) {
                let msg = err_obj
                    .get("message")
                    .and_then(Value::as_str)
                    .unwrap_or("unknown error");
                return ParsedRpcResponse::MalformedEnvelope(format!(
                    "Unmatched RPC error frame (null id): {msg}"
                ));
            }
            return ParsedRpcResponse::MalformedEnvelope(
                "Response frame missing valid 'id'".to_string(),
            );
        }
        _ => return ParsedRpcResponse::IgnoredId,
    };

    if !has_valid_version {
        return ParsedRpcResponse::InvalidForId {
            id,
            reason: "Expected jsonrpc '2.0'".to_string(),
        };
    }

    let result_field = obj.get("result");
    let error_field = obj.get("error");
    match (result_field, error_field) {
        (Some(result), None) => {
            if !result.is_object() {
                return ParsedRpcResponse::InvalidForId {
                    id,
                    reason: "RPC 'result' field must be a JSON object".to_string(),
                };
            }
            ParsedRpcResponse::Result {
                id,
                result: result.clone(),
            }
        }
        (None, Some(err_val)) => {
            let Some(err_obj) = err_val.as_object() else {
                return ParsedRpcResponse::InvalidForId {
                    id,
                    reason: "RPC 'error' field must be an object".to_string(),
                };
            };
            let Some(code) = err_obj.get("code").and_then(Value::as_i64) else {
                return ParsedRpcResponse::InvalidForId {
                    id,
                    reason: "RPC 'error.code' must be an integer".to_string(),
                };
            };
            let Some(message) = err_obj.get("message").and_then(Value::as_str) else {
                return ParsedRpcResponse::InvalidForId {
                    id,
                    reason: "RPC 'error.message' must be a string".to_string(),
                };
            };
            let data = err_obj.get("data").cloned();
            ParsedRpcResponse::Error {
                id,
                code,
                message: message.to_string(),
                data,
            }
        }
        (Some(_), Some(_)) => ParsedRpcResponse::InvalidForId {
            id,
            reason: "RPC response cannot contain both 'result' and 'error'".to_string(),
        },
        (None, None) => ParsedRpcResponse::InvalidForId {
            id,
            reason: "RPC response must contain either 'result' or 'error'".to_string(),
        },
    }
}

struct PendingState {
    map: HashMap<u64, mpsc::Sender<Result<Value, SidecarError>>>,
    closed_reason: Option<String>,
}

impl PendingState {
    fn new() -> Self {
        Self {
            map: HashMap::new(),
            closed_reason: None,
        }
    }

    fn fail_all(&mut self, reason: String, as_malformed: bool) {
        if self.closed_reason.is_none() {
            self.closed_reason = Some(reason.clone());
        }
        for (_, tx) in self.map.drain() {
            let err = if as_malformed {
                SidecarError::MalformedResponse(reason.clone())
            } else {
                SidecarError::ProcessExited(reason.clone())
            };
            let _ = tx.send(Err(err));
        }
    }
}

struct ActiveSidecar {
    pid: u32,
    mode: SidecarLaunchMode,
    stdin: Mutex<Option<ChildStdin>>,
    child: Mutex<Option<Child>>,
    #[cfg(windows)]
    job: Mutex<Option<super::windows_job::KillOnCloseJob>>,
    pending: Arc<Mutex<PendingState>>,
    notifications: Arc<Mutex<VecDeque<Value>>>,
    stderr_lines: Arc<Mutex<VecDeque<String>>>,
    alive: Arc<AtomicBool>,
    faulted: Arc<AtomicBool>,
    next_id: AtomicU64,
    stdout_thread: Mutex<Option<JoinHandle<()>>>,
    stderr_thread: Mutex<Option<JoinHandle<()>>>,
    shutdown_done: Mutex<bool>,
    shutdown_timeout: Duration,
}

impl ActiveSidecar {
    fn spawn(spec: &SidecarLaunchSpec, shutdown_timeout: Duration) -> Result<Arc<Self>, SidecarError> {
        let mut cmd = Command::new(&spec.program);
        cmd.args(&spec.args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        if let Some(dir) = &spec.current_dir {
            cmd.current_dir(dir);
        }
        for key in STRIPPED_ENV_VARS {
            cmd.env_remove(key);
        }
        for (k, v) in &spec.extra_env {
            cmd.env(k, v);
        }

        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }

        let mut child = cmd.spawn().map_err(|err| {
            SidecarError::Io(std::io::Error::new(
                err.kind(),
                format!("Failed to spawn sidecar '{}': {err}", spec.program.display()),
            ))
        })?;

        // Mandatory Windows Job Object binding so parent crash/exit terminates the child.
        // Never silently ignore failure: kill and reap the child immediately on error.
        #[cfg(windows)]
        let job = {
            use std::os::windows::io::AsRawHandle;
            use windows_sys::Win32::Foundation::HANDLE;

            let job = match super::windows_job::KillOnCloseJob::new_checked() {
                Ok(j) => j,
                Err(err) => {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(SidecarError::JobObjectFailed(format!(
                        "CreateJobObjectW/SetInformationJobObject failed: {err}"
                    )));
                }
            };
            if let Err(err) = job.assign_process_checked(child.as_raw_handle() as HANDLE) {
                let _ = child.kill();
                let _ = child.wait();
                return Err(SidecarError::JobObjectFailed(format!(
                    "AssignProcessToJobObject failed: {err}"
                )));
            }
            Some(job)
        };

        let Some(stdin) = child.stdin.take() else {
            let _ = child.kill();
            let _ = child.wait();
            return Err(SidecarError::ProcessExited(
                "Child stdin pipe unavailable".to_string(),
            ));
        };
        let Some(stdout) = child.stdout.take() else {
            let _ = child.kill();
            let _ = child.wait();
            return Err(SidecarError::ProcessExited(
                "Child stdout pipe unavailable".to_string(),
            ));
        };
        let Some(stderr) = child.stderr.take() else {
            let _ = child.kill();
            let _ = child.wait();
            return Err(SidecarError::ProcessExited(
                "Child stderr pipe unavailable".to_string(),
            ));
        };

        let pid = child.id();
        let pending = Arc::new(Mutex::new(PendingState::new()));
        let notifications = Arc::new(Mutex::new(VecDeque::with_capacity(512)));
        let stderr_lines = Arc::new(Mutex::new(VecDeque::with_capacity(MAX_STDERR_LINES)));
        let alive = Arc::new(AtomicBool::new(true));
        let faulted = Arc::new(AtomicBool::new(false));

        let stdout_thread = {
            let pending = Arc::clone(&pending);
            let alive = Arc::clone(&alive);
            let faulted = Arc::clone(&faulted);
            let notifications = Arc::clone(&notifications);
            thread::Builder::new()
                .name("lasercalc-sidecar-stdout".to_string())
                .spawn(move || {
                    let mut reader = BufReader::new(stdout);
                    loop {
                        match read_frame(&mut reader) {
                            Ok(Some(frame)) => match parse_rpc_response(frame) {
                                ParsedRpcResponse::Result { id, result } => {
                                    let tx = pending.lock().unwrap().map.remove(&id);
                                    if let Some(sender) = tx {
                                        let _ = sender.send(Ok(result));
                                    }
                                }
                                ParsedRpcResponse::Error {
                                    id,
                                    code,
                                    message,
                                    data,
                                } => {
                                    let tx = pending.lock().unwrap().map.remove(&id);
                                    if let Some(sender) = tx {
                                        let _ = sender.send(Err(SidecarError::Rpc {
                                            code,
                                            message,
                                            data,
                                        }));
                                    }
                                }
                                ParsedRpcResponse::Notification { method, params } => {
                                    if let Ok(mut queue) = notifications.lock() {
                                        if queue.len() >= 512 {
                                            queue.pop_front();
                                        }
                                        queue.push_back(json!({"method": method, "params": params}));
                                    }
                                }
                                ParsedRpcResponse::IgnoredId => {
                                    // Unknown/duplicate/non-u64 id; ignore without breaking active calls.
                                }
                                ParsedRpcResponse::InvalidForId { id, reason } => {
                                    let tx = pending.lock().unwrap().map.remove(&id);
                                    if let Some(sender) = tx {
                                        let _ = sender.send(Err(SidecarError::MalformedResponse(reason)));
                                    }
                                }
                                ParsedRpcResponse::MalformedEnvelope(reason) => {
                                    faulted.store(true, Ordering::SeqCst);
                                    alive.store(false, Ordering::SeqCst);
                                    pending.lock().unwrap().fail_all(reason, true);
                                    break;
                                }
                            },
                            Ok(None) => {
                                alive.store(false, Ordering::SeqCst);
                                pending
                                    .lock()
                                    .unwrap()
                                    .fail_all("EOF on sidecar stdout".to_string(), false);
                                break;
                            }
                            Err(err) => {
                                faulted.store(true, Ordering::SeqCst);
                                alive.store(false, Ordering::SeqCst);
                                let is_malformed = matches!(
                                    err,
                                    SidecarError::InvalidFrameLength(_)
                                        | SidecarError::TruncatedFrame { .. }
                                        | SidecarError::Json(_)
                                        | SidecarError::MalformedResponse(_)
                                );
                                pending
                                    .lock()
                                    .unwrap()
                                    .fail_all(err.to_string(), is_malformed);
                                break;
                            }
                        }
                    }
                })
                .map_err(|err| {
                    let _ = child.kill();
                    let _ = child.wait();
                    SidecarError::Io(err)
                })?
        };

        let stderr_thread = {
            let lines = Arc::clone(&stderr_lines);
            thread::Builder::new()
                .name("lasercalc-sidecar-stderr".to_string())
                .spawn(move || {
                    let mut reader = BufReader::new(stderr);
                    while let Ok(Some(line)) = read_bounded_line(&mut reader, MAX_STDERR_LINE_BYTES) {
                        if let Ok(mut guard) = lines.lock() {
                            if guard.len() >= MAX_STDERR_LINES {
                                guard.pop_front();
                            }
                            guard.push_back(line);
                        }
                    }
                })
                .map_err(|err| {
                    let _ = child.kill();
                    let _ = child.wait();
                    SidecarError::Io(err)
                })?
        };

        Ok(Arc::new(Self {
            pid,
            mode: spec.mode,
            stdin: Mutex::new(Some(stdin)),
            child: Mutex::new(Some(child)),
            #[cfg(windows)]
            job: Mutex::new(job),
            pending,
            notifications,
            stderr_lines,
            alive,
            faulted,
            next_id: AtomicU64::new(1),
            stdout_thread: Mutex::new(Some(stdout_thread)),
            stderr_thread: Mutex::new(Some(stderr_thread)),
            shutdown_done: Mutex::new(false),
            shutdown_timeout,
        }))
    }

    fn is_healthy(&self) -> bool {
        if !self.alive.load(Ordering::SeqCst) || self.faulted.load(Ordering::SeqCst) {
            return false;
        }
        let mut child_guard = match self.child.lock() {
            Ok(g) => g,
            Err(_) => return false,
        };
        match child_guard.as_mut() {
            Some(child) => match child.try_wait() {
                Ok(None) => true,
                _ => {
                    self.alive.store(false, Ordering::SeqCst);
                    false
                }
            },
            None => false,
        }
    }

    fn drain_notifications(&self) -> Vec<Value> {
        self.notifications
            .lock()
            .map(|mut queue| queue.drain(..).collect())
            .unwrap_or_default()
    }

    fn recent_stderr(&self) -> Vec<String> {
        self.stderr_lines
            .lock()
            .map(|q| q.iter().cloned().collect())
            .unwrap_or_default()
    }

    fn send_and_wait(
        &self,
        method: &str,
        params: Value,
        timeout: Duration,
    ) -> Result<Value, SidecarError> {
        let id = self.next_id.fetch_add(1, Ordering::Relaxed);
        let (tx, rx) = mpsc::channel();

        {
            let mut pending_guard = self.pending.lock().unwrap();
            if let Some(reason) = &pending_guard.closed_reason {
                return Err(SidecarError::ProcessExited(reason.clone()));
            }
            if !self.alive.load(Ordering::SeqCst) {
                return Err(SidecarError::ProcessExited(
                    "Sidecar is no longer running".to_string(),
                ));
            }
            pending_guard.map.insert(id, tx);
        }

        let request = json!({
            "jsonrpc": "2.0",
            "id": id,
            "method": method,
            "params": params,
        });

        let write_res = {
            let mut stdin_guard = self.stdin.lock().unwrap();
            match stdin_guard.as_mut() {
                Some(stdin) => write_frame(stdin, &request),
                None => Err(SidecarError::ProcessExited(
                    "Sidecar stdin pipe is closed".to_string(),
                )),
            }
        };

        if let Err(err) = write_res {
            self.pending.lock().unwrap().map.remove(&id);
            self.alive.store(false, Ordering::SeqCst);
            return Err(err);
        }

        match rx.recv_timeout(timeout) {
            Ok(result) => result,
            Err(mpsc::RecvTimeoutError::Timeout) => {
                self.pending.lock().unwrap().map.remove(&id);

                // A timed-out request may still be executing in the synchronous Python RPC
                // loop. Retire the whole process so abandoned work cannot block later calls.
                // Mark the worker as faulted before retirement. If this timeout occurs
                // inside shutdown_blocking's graceful-shutdown RPC, the outer shutdown
                // already owns shutdown_done and must perform cleanup itself.
                let already_faulted = self.faulted.swap(true, Ordering::SeqCst);
                if !already_faulted {
                    self.shutdown_blocking(self.shutdown_timeout);
                }

                Err(SidecarError::Timeout {
                    method: method.to_string(),
                    timeout_ms: timeout.as_millis() as u64,
                })
            }
            Err(mpsc::RecvTimeoutError::Disconnected) => {
                self.pending.lock().unwrap().map.remove(&id);
                Err(SidecarError::ProcessExited(
                    "Response channel closed unexpectedly".to_string(),
                ))
            }
        }
    }

    fn shutdown_blocking(&self, timeout: Duration) {
        let mut done = match self.shutdown_done.lock() {
            Ok(g) => g,
            Err(poisoned) => poisoned.into_inner(),
        };
        if *done {
            return;
        }

        let deadline = Instant::now() + timeout;

        // 1. Attempt graceful JSON-RPC engine.shutdown if stdin is still open and alive.
        if self.alive.load(Ordering::SeqCst) && !self.faulted.load(Ordering::SeqCst) {
            let ack_budget = (timeout / 2).clamp(Duration::from_millis(50), Duration::from_secs(1));
            // Prevent a timed-out shutdown RPC from recursively entering this method
            // while shutdown_done is held. This invocation remains responsible for kill/reap.
            self.faulted.store(true, Ordering::SeqCst);
            let _ = self.send_and_wait("engine.shutdown", json!({}), ack_budget);
        }

        // 2. Close stdin so the sidecar receives EOF even if it ignored engine.shutdown.
        if let Ok(mut stdin_guard) = self.stdin.lock() {
            stdin_guard.take();
        }

        // 3. Wait up to deadline for clean exit; otherwise force-kill and reap.
        if let Ok(mut child_guard) = self.child.lock() {
            if let Some(mut child) = child_guard.take() {
                let mut exited = false;
                while Instant::now() < deadline {
                    match child.try_wait() {
                        Ok(Some(_)) => {
                            exited = true;
                            break;
                        }
                        Ok(None) => thread::sleep(SHUTDOWN_POLL_INTERVAL),
                        Err(_) => break,
                    }
                }
                if !exited {
                    let _ = child.kill();
                    let _ = child.wait();
                }
            }
        }

        // 4. Close Windows Job Object handle to guarantee termination of any descendants.
        #[cfg(windows)]
        if let Ok(mut job_guard) = self.job.lock() {
            job_guard.take();
        }

        self.alive.store(false, Ordering::SeqCst);
        if let Ok(mut pending_guard) = self.pending.lock() {
            pending_guard.fail_all("Sidecar shut down".to_string(), false);
        }

        // 5. Reap pipe reader threads (child is already dead, so pipes are at EOF).
        if let Ok(mut t) = self.stdout_thread.lock() {
            if let Some(handle) = t.take() {
                let _ = handle.join();
            }
        }
        if let Ok(mut t) = self.stderr_thread.lock() {
            if let Some(handle) = t.take() {
                let _ = handle.join();
            }
        }

        *done = true;
    }
}

impl Drop for ActiveSidecar {
    fn drop(&mut self) {
        self.shutdown_blocking(self.shutdown_timeout);
    }
}

/// Thread-safe, single-instance supervisor managing the Python compute sidecar lifecycle.
pub struct SidecarSupervisor {
    launch_spec: Option<SidecarLaunchSpec>,
    config_error: Option<String>,
    default_timeout: Duration,
    shutdown_timeout: Duration,
    active: Mutex<Option<Arc<ActiveSidecar>>>,
    last_stderr: Mutex<Vec<String>>,
}

impl SidecarSupervisor {
    pub fn new(launch_spec: SidecarLaunchSpec) -> Self {
        Self::with_timeouts(launch_spec, DEFAULT_RPC_TIMEOUT, DEFAULT_SHUTDOWN_TIMEOUT)
    }

    pub fn with_timeouts(
        launch_spec: SidecarLaunchSpec,
        default_timeout: Duration,
        shutdown_timeout: Duration,
    ) -> Self {
        Self {
            launch_spec: Some(launch_spec),
            config_error: None,
            default_timeout,
            shutdown_timeout,
            active: Mutex::new(None),
            last_stderr: Mutex::new(Vec::new()),
        }
    }

    /// Creates a lazy supervisor that defers spawn errors to the first RPC call so the
    /// desktop shell can still open and display a clear diagnostic error.
    pub fn unconfigured(reason: String) -> Self {
        Self {
            launch_spec: None,
            config_error: Some(reason),
            default_timeout: DEFAULT_RPC_TIMEOUT,
            shutdown_timeout: DEFAULT_SHUTDOWN_TIMEOUT,
            active: Mutex::new(None),
            last_stderr: Mutex::new(Vec::new()),
        }
    }

    fn ensure_started(&self) -> Result<Arc<ActiveSidecar>, SidecarError> {
        let mut guard = self.active.lock().unwrap();
        if let Some(existing) = guard.as_ref() {
            if existing.is_healthy() {
                return Ok(Arc::clone(existing));
            }
        }

        // Previous process exited or faulted; save stderr diagnostics and clean it up first.
        if let Some(dead) = guard.take() {
            if let Ok(mut last) = self.last_stderr.lock() {
                *last = dead.recent_stderr();
            }
            dead.shutdown_blocking(self.shutdown_timeout);
        }

        let spec = self.launch_spec.as_ref().ok_or_else(|| {
            SidecarError::NotConfigured(
                self.config_error
                    .clone()
                    .unwrap_or_else(|| "No sidecar launch specification configured".to_string()),
            )
        })?;

        let spawned = ActiveSidecar::spawn(spec, self.shutdown_timeout)?;
        *guard = Some(Arc::clone(&spawned));
        Ok(spawned)
    }

    /// Execute an RPC request against the managed sidecar process.
    pub fn call(&self, method: &str, params: Value, timeout: Duration) -> Result<Value, SidecarError> {
        let active = self.ensure_started()?;
        let res = active.send_and_wait(method, params, timeout);
        if matches!(
            res,
            Err(SidecarError::ProcessExited(_)) | Err(SidecarError::MalformedResponse(_))
        ) {
            if let Ok(mut last) = self.last_stderr.lock() {
                *last = active.recent_stderr();
            }
        }
        res
    }

    /// Drain bounded asynchronous sidecar notifications (nesting progress/results).
    pub fn drain_notifications(&self) -> Vec<Value> {
        self.active
            .lock()
            .ok()
            .and_then(|guard| guard.as_ref().map(|active| active.drain_notifications()))
            .unwrap_or_default()
    }

    /// Invoke `engine.ping` and verify Rust's single financial-authority invariant.
    pub fn ping(&self) -> Result<SidecarPingResult, SidecarError> {
        let value = self.call("engine.ping", json!({}), self.default_timeout)?;
        let ping: SidecarPingResult = serde_json::from_value(value).map_err(|err| {
            SidecarError::MalformedResponse(format!("Invalid engine.ping payload: {err}"))
        })?;
        if ping.financial_math_enabled {
            return Err(SidecarError::SecurityInvariantViolation(
                "Python sidecar reported financial_math_enabled=true".to_string(),
            ));
        }
        Ok(ping)
    }

    /// Analyze a user-selected DXF path through the Python geometry sidecar.
    /// Parsing can be substantially slower than ping, so it uses a dedicated timeout.
    /// Estimate raster scan time from explicit image dimensions and machine settings.
    pub fn estimate_raster_time(
        &self,
        job: Value,
        profile: Value,
    ) -> Result<Value, SidecarError> {
        self.call(
            "raster.estimate",
            json!({ "job": job, "profile": profile }),
            Duration::from_secs(120),
        )
    }

    /// Build a bounded, flattened XY preview for a user-selected DXF path.
    pub fn preview_dxf(
        &self,
        file_path: String,
        unit_override_code: Option<i32>,
    ) -> Result<Value, SidecarError> {
        let mut params = json!({ "file_path": file_path });
        if let Some(code) = unit_override_code {
            params["unit_override_code"] = json!(code);
        }
        self.call("dxf.preview", params, Duration::from_secs(120))
    }

    pub fn analyze_dxf(
        &self,
        file_path: String,
        unit_override_code: Option<i32>,
        layer_mapping: Option<std::collections::HashMap<String, String>>,
        vector_machine_profile: Option<Value>,
    ) -> Result<Value, SidecarError> {
        let mut params = json!({ "file_path": file_path });
        if let Some(code) = unit_override_code {
            params["unit_override_code"] = json!(code);
        }
        if let Some(mapping) = layer_mapping {
            params["layer_mapping"] = json!(mapping);
        }
        if let Some(profile) = vector_machine_profile {
            params["vector_machine_profile"] = profile;
        }
        self.call("dxf.analyze", params, Duration::from_secs(120))
    }

    pub fn status(&self) -> SidecarStatus {
        let guard = self.active.lock().unwrap();
        if let Some(active) = guard.as_ref() {
            if active.is_healthy() {
                return SidecarStatus {
                    running: true,
                    pid: Some(active.pid),
                    launch_mode: Some(active.mode.as_str().to_string()),
                    recent_stderr: active.recent_stderr(),
                };
            }
            return SidecarStatus {
                running: false,
                pid: None,
                launch_mode: Some(active.mode.as_str().to_string()),
                recent_stderr: active.recent_stderr(),
            };
        }

        let recent_stderr = self
            .last_stderr
            .lock()
            .map(|v| v.clone())
            .unwrap_or_default();
        SidecarStatus {
            running: false,
            pid: None,
            launch_mode: self.launch_spec.as_ref().map(|s| s.mode.as_str().to_string()),
            recent_stderr,
        }
    }

    /// Gracefully shut down the active sidecar, falling back to forced termination.
    pub fn shutdown(&self) {
        let active = self.active.lock().unwrap().take();
        if let Some(proc_handle) = active {
            proc_handle.shutdown_blocking(self.shutdown_timeout);
            if let Ok(mut last) = self.last_stderr.lock() {
                *last = proc_handle.recent_stderr();
            }
        }
    }
}

impl Drop for SidecarSupervisor {
    fn drop(&mut self) {
        self.shutdown();
    }
}

fn read_bounded_line<R: BufRead>(
    reader: &mut R,
    max_bytes: usize,
) -> std::io::Result<Option<String>> {
    let mut buf = Vec::new();
    let mut total = 0usize;
    loop {
        let available = match reader.fill_buf() {
            Ok(b) => b,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(e) => return Err(e),
        };
        if available.is_empty() {
            if total == 0 {
                return Ok(None);
            }
            break;
        }
        if let Some(pos) = available.iter().position(|&b| b == b'\n') {
            let take_len = pos + 1;
            if buf.len() < max_bytes {
                let copy_len = take_len.min(max_bytes - buf.len());
                buf.extend_from_slice(&available[..copy_len]);
            }
            reader.consume(take_len);
            total += take_len;
            break;
        } else {
            let avail_len = available.len();
            if buf.len() < max_bytes {
                let copy_len = avail_len.min(max_bytes - buf.len());
                buf.extend_from_slice(&available[..copy_len]);
            }
            reader.consume(avail_len);
            total += avail_len;
        }
    }
    let mut line = String::from_utf8_lossy(&buf).into_owned();
    while line.ends_with('\n') || line.ends_with('\r') {
        line.pop();
    }
    if total > max_bytes {
        line.push_str("...[truncated]");
    }
    Ok(Some(line))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    #[test]
    fn parses_valid_result_and_error_envelopes() {
        let ok_frame = json!({
            "jsonrpc": "2.0",
            "id": 7,
            "result": { "ok": true }
        });
        assert_eq!(
            parse_rpc_response(ok_frame),
            ParsedRpcResponse::Result {
                id: 7,
                result: json!({ "ok": true }),
            }
        );

        let err_frame = json!({
            "jsonrpc": "2.0",
            "id": 8,
            "error": { "code": -32601, "message": "Unknown method" }
        });
        assert_eq!(
            parse_rpc_response(err_frame),
            ParsedRpcResponse::Error {
                id: 8,
                code: -32601,
                message: "Unknown method".to_string(),
                data: None,
            }
        );
    }

    #[test]
    fn parses_notifications_and_ignores_unknown_id_types() {
        let notif = json!({
            "jsonrpc": "2.0",
            "method": "job.progress",
            "params": { "percent": 50 }
        });
        assert_eq!(
            parse_rpc_response(notif),
            ParsedRpcResponse::Notification {
                method: "job.progress".to_string(),
                params: json!({ "percent": 50 }),
            }
        );

        let str_id = json!({
            "jsonrpc": "2.0",
            "id": "external-id",
            "result": {}
        });
        assert_eq!(parse_rpc_response(str_id), ParsedRpcResponse::IgnoredId);
    }

    #[test]
    fn rejects_malformed_rpc_envelopes() {
        let bad_version = json!({ "jsonrpc": "1.0", "id": 1, "result": {} });
        assert!(matches!(
            parse_rpc_response(bad_version),
            ParsedRpcResponse::InvalidForId { id: 1, .. }
        ));

        let both = json!({
            "jsonrpc": "2.0",
            "id": 2,
            "result": {},
            "error": { "code": -1, "message": "boom" }
        });
        assert!(matches!(
            parse_rpc_response(both),
            ParsedRpcResponse::InvalidForId { id: 2, .. }
        ));

        let neither = json!({ "jsonrpc": "2.0", "id": 3 });
        assert!(matches!(
            parse_rpc_response(neither),
            ParsedRpcResponse::InvalidForId { id: 3, .. }
        ));

        let bad_result_type = json!({ "jsonrpc": "2.0", "id": 4, "result": [1, 2, 3] });
        assert!(matches!(
            parse_rpc_response(bad_result_type),
            ParsedRpcResponse::InvalidForId { id: 4, .. }
        ));

        let bad_error_obj = json!({ "jsonrpc": "2.0", "id": 5, "error": "oops" });
        assert!(matches!(
            parse_rpc_response(bad_error_obj),
            ParsedRpcResponse::InvalidForId { id: 5, .. }
        ));

        let null_id_error = json!({
            "jsonrpc": "2.0",
            "id": null,
            "error": { "code": -32700, "message": "Parse error" }
        });
        assert!(matches!(
            parse_rpc_response(null_id_error),
            ParsedRpcResponse::MalformedEnvelope(_)
        ));
    }

    #[test]
    fn read_bounded_line_caps_long_lines_and_handles_crlf() {
        let mut input = Cursor::new(b"first\r\n0123456789abcdef\nlast".to_vec());
        assert_eq!(
            read_bounded_line(&mut input, 8).unwrap(),
            Some("first".to_string())
        );
        let truncated = read_bounded_line(&mut input, 8).unwrap().unwrap();
        assert!(truncated.starts_with("01234567"));
        assert!(truncated.ends_with("...[truncated]"));
        assert_eq!(
            read_bounded_line(&mut input, 8).unwrap(),
            Some("last".to_string())
        );
        assert_eq!(read_bounded_line(&mut input, 8).unwrap(), None);
    }

    #[test]
    fn timed_out_request_kills_sidecar_and_next_call_restarts_it() {
        use std::fs;
        use std::time::{SystemTime, UNIX_EPOCH};

        let unique = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let dir = std::env::temp_dir().join(format!(
            "lasercalc-sidecar-timeout-{}-{unique}",
            std::process::id()
        ));
        fs::create_dir_all(&dir).unwrap();
        let script = dir.join("fake_sidecar.py");
        fs::write(
            &script,
            r#"import json, struct, sys, time
while True:
    header = sys.stdin.buffer.read(4)
    if not header:
        break
    size = struct.unpack(">I", header)[0]
    request = json.loads(sys.stdin.buffer.read(size))
    if request["method"] == "slow":
        time.sleep(5)
        continue
    response = {"jsonrpc": "2.0", "id": request["id"], "result": {"pong": True}}
    payload = json.dumps(response).encode("utf-8")
    sys.stdout.buffer.write(struct.pack(">I", len(payload)) + payload)
    sys.stdout.buffer.flush()
"#,
        )
        .unwrap();

        let python = find_python_executable();
        let spec = SidecarLaunchSpec::custom(
            python,
            vec!["-u".to_string(), script.to_string_lossy().into_owned()],
        );
        let supervisor = SidecarSupervisor::with_timeouts(
            spec,
            Duration::from_secs(1),
            Duration::from_millis(300),
        );

        let timed_out = supervisor.call("slow", json!({}), Duration::from_millis(100));
        assert!(matches!(timed_out, Err(SidecarError::Timeout { .. })));
        assert!(!supervisor.status().running, "timed-out sidecar must be stopped");

        let restarted = supervisor.call("engine.ping", json!({}), Duration::from_secs(2));
        assert_eq!(restarted.unwrap(), json!({"pong": true}));
        assert!(supervisor.status().running);

        supervisor.shutdown();
        let _ = fs::remove_dir_all(dir);
    }

    #[test]
    fn production_resolution_never_falls_back_to_system_python() {
        let empty_dir = std::env::temp_dir().join("lasercalc-nonexistent-resources-check");
        let err = SidecarLaunchSpec::resolve_with_mode(Some(&empty_dir), false)
            .expect_err("production mode must fail when packaged binary is missing");
        assert!(matches!(err, SidecarError::ExecutableNotFound(_)));
    }
}
