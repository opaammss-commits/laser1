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


#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewOrderItem {
    pub description: String,
    pub quantity_milli: i64,
    pub unit_price_rial: i64,
    pub materials: Vec<NewOrderItemMaterial>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewOrderItemMaterial {
    pub material_id: String,
    pub quantity_milli: i64,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewOrder {
    pub customer_id: Option<String>,
    pub items: Vec<NewOrderItem>,
    pub discount_rial: i64,
    pub tax_rial: i64,
    pub notes: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct UpdateOrder {
    pub id: String,
    pub customer_id: Option<String>,
    pub items: Vec<NewOrderItem>,
    pub discount_rial: i64,
    pub tax_rial: i64,
    pub notes: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct OrderItem {
    pub id: String,
    pub description: String,
    pub quantity_milli: i64,
    pub unit_price_rial: i64,
    pub line_total_rial: i64,
    pub material_cost_rial: i64,
    pub materials: Vec<OrderItemMaterialSnapshot>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct OrderItemMaterialSnapshot {
    pub material_id: String,
    pub material_name: String,
    pub stock_unit: String,
    pub quantity_milli: i64,
    pub unit_cost_rial: i64,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct Order {
    pub id: String,
    pub order_number: String,
    pub customer_id: Option<String>,
    pub customer_name: Option<String>,
    pub status: String,
    pub subtotal_rial: i64,
    pub discount_rial: i64,
    pub tax_rial: i64,
    pub total_rial: i64,
    pub paid_rial: i64,
    pub balance_rial: i64,
    pub notes: Option<String>,
    pub created_at: String,
    pub updated_at: String,
    pub completed_at: Option<String>,
    pub items: Vec<OrderItem>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewPayment {
    pub order_id: String,
    pub amount_rial: i64,
    pub payment_method: String,
    pub reference: Option<String>,
    pub note: Option<String>,
    pub paid_at: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewRefund {
    pub order_id: String,
    pub amount_rial: i64,
    pub payment_method: String,
    pub note: Option<String>,
    pub paid_at: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewCashOutflow {
    pub amount_rial: i64,
    pub payment_method: String,
    pub category: String,
    pub reference: Option<String>,
    pub note: Option<String>,
    pub paid_at: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewCashInflow {
    pub amount_rial: i64,
    pub payment_method: String,
    pub category: String,
    pub reference: Option<String>,
    pub note: Option<String>,
    pub paid_at: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewOrderCost {
    pub order_id: String,
    pub cost_type: String,
    pub description: String,
    pub amount_rial: i64,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct OrderCost {
    pub id: String,
    pub order_id: String,
    pub cost_type: String,
    pub description: String,
    pub amount_rial: i64,
    pub created_at: String,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct Payment {
    pub id: String,
    pub order_id: Option<String>,
    pub direction: String,
    pub amount_rial: i64,
    pub payment_method: String,
    pub category: Option<String>,
    pub reference: Option<String>,
    pub note: Option<String>,
    pub paid_at: String,
    pub created_at: String,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct FinancialSummary {
    pub completed_orders_count: i64,
    pub completed_revenue_rial: i64,
    pub material_cost_rial: i64,
    pub order_cost_rial: i64,
    pub standalone_income_rial: i64,
    pub gross_profit_rial: i64,
    pub customer_receipts_rial: i64,
    pub cash_outflows_rial: i64,
    pub operating_expenses_rial: i64,
    pub refunds_rial: i64,
    pub net_profit_rial: i64,
    pub outstanding_order_balance_rial: i64,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct Product {
    pub id: String,
    pub sku: Option<String>,
    pub name: String,
    pub description: Option<String>,
    pub specifications_json: String,
    pub material_id: Option<String>,
    pub material_quantity_milli: Option<i64>,
    pub base_price_rial: Option<i64>,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct NewProduct {
    pub sku: Option<String>,
    pub name: String,
    pub description: Option<String>,
    pub specifications_json: String,
    pub material_id: Option<String>,
    pub material_quantity_milli: Option<i64>,
    pub base_price_rial: Option<i64>,
}

#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct ProductUpdate {
    pub id: String,
    pub sku: Option<String>,
    pub name: String,
    pub description: Option<String>,
    pub specifications_json: String,
    pub material_id: Option<String>,
    pub material_quantity_milli: Option<i64>,
    pub base_price_rial: Option<i64>,
}

pub trait AppRepository: Send + Sync {
    fn load_bootstrap_config(&self) -> Result<BootstrapConfig, RepoError>;
    fn save_bootstrap_config(&self, config: &BootstrapConfig) -> Result<(), RepoError>;
    fn list_profiles(&self, category: &str) -> Result<Vec<PersistentProfile>, RepoError>;
    fn save_profile(&self, profile: &PersistentProfile) -> Result<(), RepoError>;
    fn delete_profile(&self, category: &str, id: &str) -> Result<(), RepoError>;
    fn list_products(&self, search: Option<&str>) -> Result<Vec<Product>, RepoError>;
    fn create_product(&self, product: &NewProduct) -> Result<Product, RepoError>;
    fn update_product(&self, product: &ProductUpdate) -> Result<Product, RepoError>;
    fn archive_product(&self, id: &str) -> Result<(), RepoError>;
    fn list_customers(&self, search: Option<&str>) -> Result<Vec<Customer>, RepoError>;
    fn create_customer(&self, customer: &NewCustomer) -> Result<Customer, RepoError>;
    fn update_customer(&self, customer: &CustomerUpdate) -> Result<Customer, RepoError>;
    fn archive_customer(&self, id: &str) -> Result<(), RepoError>;
    fn list_materials(&self, search: Option<&str>) -> Result<Vec<Material>, RepoError>;
    fn create_material(&self, material: &NewMaterial) -> Result<Material, RepoError>;
    fn create_material_with_opening_stock(&self, material: &NewMaterial, opening_stock_milli: i64, note: Option<&str>) -> Result<Material, RepoError>;
    fn update_material(&self, material: &MaterialUpdate) -> Result<Material, RepoError>;
    fn archive_material(&self, id: &str) -> Result<(), RepoError>;
    fn record_inventory_movement(&self, movement: &NewInventoryMovement) -> Result<Material, RepoError>;
    fn list_orders(&self, search: Option<&str>) -> Result<Vec<Order>, RepoError>;
    fn create_order(&self, order: &NewOrder) -> Result<Order, RepoError>;
    fn update_order(&self, order: &UpdateOrder) -> Result<Order, RepoError>;
    fn update_order_status(&self, id: &str, status: &str) -> Result<Order, RepoError>;
    fn list_order_payments(&self, order_id: &str) -> Result<Vec<Payment>, RepoError>;
    fn record_order_payment(&self, payment: &NewPayment) -> Result<Order, RepoError>;
    fn record_order_refund(&self, refund: &NewRefund) -> Result<Order, RepoError>;
    fn record_cash_outflow(&self, outflow: &NewCashOutflow) -> Result<Payment, RepoError>;
    fn list_cash_outflows(&self) -> Result<Vec<Payment>, RepoError>;
    fn record_cash_inflow(&self, inflow: &NewCashInflow) -> Result<Payment, RepoError>;
    fn list_cash_inflows(&self) -> Result<Vec<Payment>, RepoError>;
    fn replace_order_costs(&self, order_id: &str, costs: &[NewOrderCost]) -> Result<Vec<OrderCost>, RepoError>;
    fn list_order_costs(&self, order_id: &str) -> Result<Vec<OrderCost>, RepoError>;
    fn get_financial_summary(&self) -> Result<FinancialSummary, RepoError>;
    fn close(&self) -> Result<(), RepoError> {
        Ok(())
    }
}
