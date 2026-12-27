//! Python sidecar supervisor using length-prefixed JSON-RPC 2.0 over anonymous stdio pipes.
//!
//! Security boundary (ADR-005): application-isolated local compute worker.
//! No listening TCP ports, no DB credentials handed to Python, stderr separated to logs.
//! On Windows, attaches the child process to a Job Object with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE.

use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::io::{Read, Write};
use thiserror::Error;

const MAX_FRAME_BYTES: usize = 16 * 1024 * 1024;

#[derive(Debug, Error)]
pub enum SidecarError {
    #[error("IO error communicating with sidecar: {0}")]
    Io(#[from] std::io::Error),
    #[error("Invalid RPC frame length: {0}")]
    InvalidFrameLength(usize),
    #[error("JSON serialization error: {0}")]
    Json(#[from] serde_json::Error),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SidecarPingResult {
    pub engine_version: String,
    pub protocol_version: String,
    pub python_version: String,
    pub capabilities: Vec<String>,
    pub financial_math_enabled: bool,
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
    match reader.read_exact(&mut header) {
        Ok(()) => {}
        Err(err) if err.kind() == std::io::ErrorKind::UnexpectedEof => return Ok(None),
        Err(err) => return Err(SidecarError::Io(err)),
    }
    let len = u32::from_be_bytes(header) as usize;
    if len == 0 || len > MAX_FRAME_BYTES {
        return Err(SidecarError::InvalidFrameLength(len));
    }
    let mut buf = vec![0u8; len];
    reader.read_exact(&mut buf)?;
    let value: Value = serde_json::from_slice(&buf)?;
    Ok(Some(value))
}

#[cfg(windows)]
pub mod windows_job {
    use std::ffi::c_void;
    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
        SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };

    pub struct KillOnCloseJob(HANDLE);

    impl KillOnCloseJob {
        pub fn new() -> Option<Self> {
            unsafe {
                let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
                if job.is_null() || job == INVALID_HANDLE_VALUE {
                    return None;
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
                    CloseHandle(job);
                    return None;
                }
                Some(Self(job))
            }
        }

        pub fn assign_process(&self, process_handle: HANDLE) -> bool {
            unsafe { AssignProcessToJobObject(self.0, process_handle) != 0 }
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
            let job = KillOnCloseJob::new().expect("CreateJobObjectW + SetInformationJobObject failed");
            drop(job);
        }

        #[test]
        fn assigns_child_process_and_terminates_on_drop() {
            let job = KillOnCloseJob::new().expect("CreateJobObjectW failed");
            let mut child = Command::new("ping")
                .args(["-n", "30", "127.0.0.1"])
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()
                .expect("Failed to spawn ping child process");

            let assigned = job.assign_process(child.as_raw_handle() as HANDLE);
            if !assigned {
                let _ = child.kill();
                let _ = child.wait();
                panic!("AssignProcessToJobObject returned false");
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
}
