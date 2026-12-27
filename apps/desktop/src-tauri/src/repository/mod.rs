//! Repository abstraction seam for single-PC SQLite today and future multi-PC LAN service.
//!
//! NOTE: Never place raw SQLite files on SMB/Windows file shares for multi-PC writes.
//! Future multi-PC support swaps `SqliteLocalRepository` for a network-backed implementation
//! implementing this exact trait.

use crate::config::BootstrapConfig;
use thiserror::Error;

#[derive(Debug, Error)]
pub enum RepoError {
    #[error("Storage error: {0}")]
    Storage(String),
}

pub trait AppRepository: Send + Sync {
    fn load_bootstrap_config(&self) -> Result<BootstrapConfig, RepoError>;
    fn save_bootstrap_config(&self, config: &BootstrapConfig) -> Result<(), RepoError>;
}
