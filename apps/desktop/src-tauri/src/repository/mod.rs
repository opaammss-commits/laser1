//! Repository abstraction seam for single-PC SQLite today and future multi-PC LAN service.
//!
//! NOTE: Never place raw SQLite files on SMB/Windows file shares for multi-PC writes.
//! Future multi-PC support swaps `SqliteLocalRepository` for a network-backed implementation
//! implementing this exact trait.

pub mod sqlite;

use crate::config::BootstrapConfig;
use thiserror::Error;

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
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct Customer {
    pub id: String,
    pub full_name: String,
    pub phone: Option<String>,
    pub email: Option<String>,
    pub notes: Option<String>,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewCustomer {
    pub full_name: String,
    pub phone: Option<String>,
    pub email: Option<String>,
    pub notes: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct CustomerUpdate {
    pub id: String,
    pub full_name: String,
    pub phone: Option<String>,
    pub email: Option<String>,
    pub notes: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct Material {
    pub id: String,
    pub name: String,
    pub material_type: String,
    pub thickness_microns: Option<i64>,
    pub stock_unit: String,
    pub reorder_level_milli: i64,
    pub default_unit_cost_rial: i64,
    pub stock_quantity_milli: i64,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewMaterial {
    pub name: String,
    pub material_type: String,
    pub thickness_microns: Option<i64>,
    pub stock_unit: String,
    pub reorder_level_milli: i64,
    pub default_unit_cost_rial: i64,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct MaterialUpdate {
    pub id: String,
    pub name: String,
    pub material_type: String,
    pub thickness_microns: Option<i64>,
    pub stock_unit: String,
    pub reorder_level_milli: i64,
    pub default_unit_cost_rial: i64,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewInventoryMovement {
    pub material_id: String,
    pub quantity_delta_milli: i64,
    pub unit_cost_rial: i64,
    pub movement_type: String,
    pub reference_type: Option<String>,
    pub reference_id: Option<String>,
    pub note: Option<String>,
}

pub trait AppRepository: Send + Sync {
    fn load_bootstrap_config(&self) -> Result<BootstrapConfig, RepoError>;
    fn save_bootstrap_config(&self, config: &BootstrapConfig) -> Result<(), RepoError>;
    fn list_customers(&self, search: Option<&str>) -> Result<Vec<Customer>, RepoError>;
    fn create_customer(&self, customer: &NewCustomer) -> Result<Customer, RepoError>;
    fn update_customer(&self, customer: &CustomerUpdate) -> Result<Customer, RepoError>;
    fn archive_customer(&self, id: &str) -> Result<(), RepoError>;
    fn list_materials(&self, search: Option<&str>) -> Result<Vec<Material>, RepoError>;
    fn create_material(&self, material: &NewMaterial) -> Result<Material, RepoError>;
    fn update_material(&self, material: &MaterialUpdate) -> Result<Material, RepoError>;
    fn archive_material(&self, id: &str) -> Result<(), RepoError>;
    fn record_inventory_movement(&self, movement: &NewInventoryMovement) -> Result<Material, RepoError>;
    fn close(&self) -> Result<(), RepoError> {
        Ok(())
    }
}
