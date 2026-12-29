//! Repository abstraction seam for single-PC SQLite today and future multi-PC LAN service.
//!
//! NOTE: Never place raw SQLite files on SMB/Windows file shares for multi-PC writes.
//! Future multi-PC support swaps `SqliteLocalRepository` for a network-backed implementation
//! implementing this exact trait.

pub mod management;
pub mod management_schema;
pub mod sqlite;

use crate::config::BootstrapConfig;
use thiserror::Error;

pub use management::{
    CustomerInput, CustomerRecord, ManagementRepository, OrderInput, OrderItemInput,
    OrderItemRecord, OrderRecord, PaymentInput, PaymentRecord, ProductInput, ProductRecord,
};
pub use sqlite::{SqliteLocalRepository, CURRENT_SCHEMA_VERSION};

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
    #[error("Validation failed: {0}")]
    Validation(String),
    #[error("Record not found: {0}")]
    NotFound(String),
}

pub trait AppRepository: Send + Sync {
    fn load_bootstrap_config(&self) -> Result<BootstrapConfig, RepoError>;
    fn save_bootstrap_config(&self, config: &BootstrapConfig) -> Result<(), RepoError>;
    fn close(&self) -> Result<(), RepoError> {
        Ok(())
    }
}
