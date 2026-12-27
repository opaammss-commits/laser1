//! Python sidecar supervisor using length-prefixed JSON-RPC 2.0 over anonymous stdio pipes.
//!
//! Security boundary (ADR-005): application-isolated local compute worker.
//! No listening TCP ports, no DB credentials handed to Python, stderr separated to logs.
//! On Windows, attaches the child process to a Job Object with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE.

pub mod supervisor;

use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::io::{Read, Write};
use thiserror::Error;

pub use supervisor::{
    parse_rpc_response, ParsedRpcResponse, SidecarLaunchMode, SidecarLaunchSpec, SidecarStatus,
    SidecarSupervisor, DEFAULT_RPC_TIMEOUT, DEFAULT_SHUTDOWN_TIMEOUT, EXPECTED_PROTOCOL_VERSION,
};

pub const MAX_FRAME_BYTES: usize = 16 * 1024 * 1024;

#[derive(Debug, Error)]
pub enum SidecarError {
    #[error("IO error communicating with sidecar: {0}")]
    Io(#[from] std::io::Error),
    #[error("Invalid RPC frame length: {0}")]
    InvalidFrameLength(usize),
    #[error("Truncated RPC frame: expected {expected} bytes, got {got}")]
    TruncatedFrame { expected: usize, got: usize },
    #[error("JSON serialization error: {0}")]
    Json(#[from] serde_json::Error),
    #[error("Malformed RPC response: {0}")]
    MalformedResponse(String),
    #[error("JSON-RPC error {code}: {message}")]
    Rpc {
        code: i64,
        message: String,
        data: Option<Value>,
    },
    #[error("Sidecar RPC timed out after {timeout_ms} ms for method '{method}'")]
    Timeout { method: String, timeout_ms: u64 },
    #[error("Sidecar process exited: {0}")]
    ProcessExited(String),
    #[error("Sidecar executable not found: {0}")]
    ExecutableNotFound(String),
    #[error("Failed to configure Windows Job Object for sidecar: {0}")]
    JobObjectFailed(String),
    #[error("Sidecar security invariant violated: {0}")]
    SecurityInvariantViolation(String),
    #[error("Sidecar supervisor is not configured: {0}")]
    NotConfigured(String),
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SidecarPingResult {
    pub engine_version: String,
    pub protocol_version: String,
    pub python_version: String,
    pub capabilities: Vec<String>,
    pub financial_math_enabled: bool,
}

fn read_exact_or_eof<R: Read>(reader: &mut R, buf: &mut [u8]) -> Result<bool, SidecarError> {
    let mut read_so_far = 0usize;
    while read_so_far < buf.len() {
        match reader.read(&mut buf[read_so_far..]) {
            Ok(0) => {
                if read_so_far == 0 {
                    return Ok(false);
                }
                return Err(SidecarError::TruncatedFrame {
                    expected: buf.len(),
                    got: read_so_far,
                });
            }
            Ok(n) => read_so_far += n,
            Err(err) if err.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(err) => return Err(SidecarError::Io(err)),
        }
    }
    Ok(true)
}

pub fn write_frame<W: Write>(writer: &mut W, payload: &Value) -> Result<(), SidecarError> {
    let encoded = serde_json::to_vec(payload)?;
    if encoded.is_empty() || encoded.len() > MAX_FRAME_BYTES {
        return Err(SidecarError::InvalidFrameLength(encoded.len()));
    }
    let len_header = (encoded.len() as u32).to_be_bytes();
    writer.write_all(&len_header)?;
    writer.write_all(&encoded)?;
    writer.flush()?;
    Ok(())
}

pub fn read_frame<R: Read>(reader: &mut R) -> Result<Option<Value>, SidecarError> {
    let mut header = [0u8; 4];
    if !read_exact_or_eof(reader, &mut header)? {
        return Ok(None);
    }
    let len = u32::from_be_bytes(header) as usize;
    if len == 0 || len > MAX_FRAME_BYTES {
        return Err(SidecarError::InvalidFrameLength(len));
    }
    let mut buf = vec![0u8; len];
    if !read_exact_or_eof(reader, &mut buf)? {
        return Err(SidecarError::TruncatedFrame {
            expected: len,
            got: 0,
        });
    }
    let value: Value = serde_json::from_slice(&buf)?;
    if !value.is_object() {
        return Err(SidecarError::MalformedResponse(
            "JSON-RPC frame must be a JSON object".to_string(),
        ));
    }
    Ok(Some(value))
}

#[cfg(windows)]
pub mod windows_job {
    use std::ffi::c_void;
    use std::io;
    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
        SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };

    pub struct KillOnCloseJob(HANDLE);

    // Kernel Job Object handle is owned exclusively by KillOnCloseJob and closed once on Drop.
    // AssignProcessToJobObject is thread-safe for concurrent kernel handle use.
    unsafe impl Send for KillOnCloseJob {}
    unsafe impl Sync for KillOnCloseJob {}

    impl KillOnCloseJob {
        pub fn new_checked() -> Result<Self, io::Error> {
            unsafe {
                let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
                if job.is_null() || job == INVALID_HANDLE_VALUE {
                    return Err(io::Error::last_os_error());
                }
                let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                let ok = SetInformationJobObject(
                    job,
                    JobObjectExtendedLimitInformation,
                    &info as *const _ as *const c_void,
                    std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
                );
                if ok == 0 {
                    let err = io::Error::last_os_error();
                    CloseHandle(job);
                    return Err(err);
                }
                Ok(Self(job))
            }
        }

        pub fn new() -> Option<Self> {
            Self::new_checked().ok()
        }

        pub fn assign_process_checked(&self, process_handle: HANDLE) -> Result<(), io::Error> {
            let ok = unsafe { AssignProcessToJobObject(self.0, process_handle) };
            if ok == 0 {
                Err(io::Error::last_os_error())
            } else {
                Ok(())
            }
        }

        pub fn assign_process(&self, process_handle: HANDLE) -> bool {
            self.assign_process_checked(process_handle).is_ok()
        }
    }

    impl Drop for KillOnCloseJob {
        fn drop(&mut self) {
            unsafe {
                CloseHandle(self.0);
            }
        }
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        use std::os::windows::io::AsRawHandle;
        use std::process::{Command, Stdio};
        use std::time::{Duration, Instant};

        #[test]
        fn creates_and_drops_kill_on_close_job() {
            let job = KillOnCloseJob::new_checked()
                .expect("CreateJobObjectW + SetInformationJobObject failed");
            drop(job);
        }

        #[test]
        fn assigns_child_process_and_terminates_on_drop() {
            let job = KillOnCloseJob::new_checked().expect("CreateJobObjectW failed");
            let mut child = Command::new("ping")
                .args(["-n", "30", "127.0.0.1"])
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()
                .expect("Failed to spawn ping child process");

            if let Err(err) = job.assign_process_checked(child.as_raw_handle() as HANDLE) {
                let _ = child.kill();
                let _ = child.wait();
                panic!("AssignProcessToJobObject failed: {err}");
            }

            drop(job);

            let deadline = Instant::now() + Duration::from_secs(5);
            let mut exited = false;
            while Instant::now() < deadline {
                if child.try_wait().expect("try_wait failed").is_some() {
                    exited = true;
                    break;
                }
                std::thread::sleep(Duration::from_millis(50));
            }
            if !exited {
                let _ = child.kill();
                let _ = child.wait();
                panic!("Child process did not terminate after KillOnCloseJob drop");
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    #[test]
    fn frame_round_trip_utf8_persian() {
        let payload = serde_json::json!({
            "jsonrpc": "2.0",
            "id": 1,
            "params": { "note": "آزمون فریم دودویی" }
        });
        let mut buf = Vec::new();
        write_frame(&mut buf, &payload).expect("write_frame failed");
        let mut cursor = Cursor::new(buf);
        let decoded = read_frame(&mut cursor).expect("read_frame failed");
        assert_eq!(decoded, Some(payload));
    }

    #[test]
    fn frame_eof_and_zero_length_handling() {
        let mut empty = Cursor::new(Vec::<u8>::new());
        assert!(read_frame(&mut empty).expect("eof read failed").is_none());

        let mut zero_len = Cursor::new(vec![0u8, 0u8, 0u8, 0u8]);
        assert!(matches!(
            read_frame(&mut zero_len),
            Err(SidecarError::InvalidFrameLength(0))
        ));
    }

    #[test]
    fn frame_rejects_oversized_and_truncated_headers() {
        let mut oversized = Cursor::new(((MAX_FRAME_BYTES + 1) as u32).to_be_bytes().to_vec());
        assert!(matches!(
            read_frame(&mut oversized),
            Err(SidecarError::InvalidFrameLength(_))
        ));

        let mut truncated_header = Cursor::new(vec![0u8, 0u8]);
        assert!(matches!(
            read_frame(&mut truncated_header),
            Err(SidecarError::TruncatedFrame { expected: 4, got: 2 })
        ));

        let mut truncated_payload = Cursor::new(vec![0u8, 0u8, 0u8, 10u8, b'{', b'}']);
        assert!(matches!(
            read_frame(&mut truncated_payload),
            Err(SidecarError::TruncatedFrame {
                expected: 10,
                got: 2
            })
        ));
    }

    #[test]
    fn frame_rejects_non_object_and_invalid_json() {
        let array_bytes = b"[1,2,3]";
        let mut frame = Vec::new();
        frame.extend_from_slice(&(array_bytes.len() as u32).to_be_bytes());
        frame.extend_from_slice(array_bytes);
        let mut cursor = Cursor::new(frame);
        assert!(matches!(
            read_frame(&mut cursor),
            Err(SidecarError::MalformedResponse(_))
        ));

        let bad_json = b"{not json";
        let mut frame2 = Vec::new();
        frame2.extend_from_slice(&(bad_json.len() as u32).to_be_bytes());
        frame2.extend_from_slice(bad_json);
        let mut cursor2 = Cursor::new(frame2);
        assert!(matches!(read_frame(&mut cursor2), Err(SidecarError::Json(_))));
    }
}
