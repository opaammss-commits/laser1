//! Repository abstraction seam for single-PC SQLite today and future multi-PC LAN service.
//!
//! NOTE: Never place raw SQLite files on SMB/Windows file shares for multi-PC writes.
//! Future multi-PC support swaps `SqliteLocalRepository` for a network-backed implementation
//! implementing this exact trait.

pub mod sqlite;

use crate::config::BootstrapConfig;
use thiserror::Error;

pub use sqlite::{SqliteLocalRepository, CURRENT_SCHEMA_VERSION};

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PersistentProfile {
    pub id: String,
    pub category: String,
    pub name: String,
    pub payload: serde_json::Value,
    pub is_default: bool,
}


#[derive(Debug, Error)]
pub enum RepoError {
    #[error("Storage error: {0}")]
    Storage(String),
    #[error("Invalid bootstrap configuration: {0}")]
    InvalidConfig(String),
    #[error("Bootstrap configuration record is missing from the database")]
    MissingConfig,
    #[error("Unsupported database schema version {found} (supported up to {supported})")]
    UnsupportedSchemaVersion { found: i64, supported: i64 },
    #[error("Database is corrupt or unreadable (file preserved untouched): {0}")]
    CorruptDatabase(String),
    #[error("Persistent DataRoot unavailable: {0}")]
    DataRootUnavailable(String),
    #[error("Database connection is already closed")]
    Closed,
}

pub trait AppRepository: Send + Sync {
    fn load_bootstrap_config(&self) -> Result<BootstrapConfig, RepoError>;
    fn save_bootstrap_config(&self, config: &BootstrapConfig) -> Result<(), RepoError>;
    fn list_profiles(&self, category: &str) -> Result<Vec<PersistentProfile>, RepoError>;
    fn save_profile(&self, profile: &PersistentProfile) -> Result<(), RepoError>;
    fn delete_profile(&self, category: &str, id: &str) -> Result<(), RepoError>;
    fn close(&self) -> Result<(), RepoError> {
        Ok(())
    }
}
