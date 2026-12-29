//! Phase 0 Tauri invoke commands.

use crate::config::BootstrapConfig;
use crate::money::{MoneyAmount, WholeTomanRoundingResult};
use crate::repository::{AppRepository, CustomerInput, ManagementRepository, OrderInput, PaymentInput, ProductInput};
use crate::sidecar::{SidecarPingResult, SidecarStatus, SidecarSupervisor};
use std::sync::Arc;
use tauri::State;

#[tauri::command]
pub async fn get_bootstrap_info(
    repo: State<'_, Arc<dyn AppRepository>>,
) -> Result<BootstrapConfig, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.load_bootstrap_config())
        .await
        .map_err(|e| format!("Load bootstrap config task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn save_bootstrap_info(
    repo: State<'_, Arc<dyn AppRepository>>,
    config: BootstrapConfig,
) -> Result<BootstrapConfig, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || {
        repo.save_bootstrap_config(&config)?;
        repo.load_bootstrap_config()
    })
    .await
    .map_err(|e| format!("Save bootstrap config task failed: {e}"))?
    .map_err(|e| e.to_string())
}

#[tauri::command]
pub fn convert_rial_to_toman(rial_str: String) -> Result<WholeTomanRoundingResult, String> {
    let rial = rial_str
        .parse::<i64>()
        .map_err(|_| "Invalid signed 64-bit integer Rial string".to_string())?;
    MoneyAmount::from_rial(rial)
        .round_to_whole_toman()
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn ping_sidecar(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
) -> Result<SidecarPingResult, String> {
    let sup = Arc::clone(supervisor.inner());
    tauri::async_runtime::spawn_blocking(move || sup.ping())
        .await
        .map_err(|e| format!("Sidecar ping task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn get_sidecar_status(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
) -> Result<SidecarStatus, String> {
    let sup = Arc::clone(supervisor.inner());
    tauri::async_runtime::spawn_blocking(move || sup.status())
        .await
        .map_err(|e| format!("Sidecar status task failed: {e}"))
}


#[tauri::command]
pub async fn create_customer(repo: State<'_, Arc<dyn ManagementRepository>>, input: CustomerInput) -> Result<crate::repository::CustomerRecord, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.create_customer(input)).await
        .map_err(|e| format!("Create customer task failed: {e}"))?.map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn get_customer(repo: State<'_, Arc<dyn ManagementRepository>>, id: String) -> Result<Option<crate::repository::CustomerRecord>, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.get_customer(&id)).await
        .map_err(|e| format!("Get customer task failed: {e}"))?.map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn list_customers(repo: State<'_, Arc<dyn ManagementRepository>>, include_archived: bool) -> Result<Vec<crate::repository::CustomerRecord>, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_customers(include_archived)).await
        .map_err(|e| format!("List customers task failed: {e}"))?.map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn update_customer(repo: State<'_, Arc<dyn ManagementRepository>>, id: String, input: CustomerInput) -> Result<crate::repository::CustomerRecord, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.update_customer(&id,input)).await
        .map_err(|e| format!("Update customer task failed: {e}"))?.map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn archive_customer(repo: State<'_, Arc<dyn ManagementRepository>>, id: String) -> Result<(), String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.archive_customer(&id)).await
        .map_err(|e| format!("Archive customer task failed: {e}"))?.map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn create_product(repo: State<'_, Arc<dyn ManagementRepository>>, input: ProductInput) -> Result<crate::repository::ProductRecord, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.create_product(input)).await
        .map_err(|e| format!("Create product task failed: {e}"))?.map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn get_product(repo: State<'_, Arc<dyn ManagementRepository>>, id: String) -> Result<Option<crate::repository::ProductRecord>, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.get_product(&id)).await
        .map_err(|e| format!("Get product task failed: {e}"))?.map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn list_products(repo: State<'_, Arc<dyn ManagementRepository>>, include_archived: bool) -> Result<Vec<crate::repository::ProductRecord>, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_products(include_archived)).await
        .map_err(|e| format!("List products task failed: {e}"))?.map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn update_product(repo: State<'_, Arc<dyn ManagementRepository>>, id: String, input: ProductInput) -> Result<crate::repository::ProductRecord, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.update_product(&id,input)).await
        .map_err(|e| format!("Update product task failed: {e}"))?.map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn archive_product(repo: State<'_, Arc<dyn ManagementRepository>>, id: String) -> Result<(), String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.archive_product(&id)).await
        .map_err(|e| format!("Archive product task failed: {e}"))?.map_err(|e| e.to_string())
}


#[tauri::command]
pub async fn create_order(repo: State<'_, Arc<dyn ManagementRepository>>, input: OrderInput) -> Result<crate::repository::OrderRecord, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.create_order(input)).await
        .map_err(|e|format!("Create order task failed: {e}"))?.map_err(|e|e.to_string())
}
#[tauri::command]
pub async fn get_order(repo: State<'_, Arc<dyn ManagementRepository>>, id: String) -> Result<Option<crate::repository::OrderRecord>, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.get_order(&id)).await
        .map_err(|e|format!("Get order task failed: {e}"))?.map_err(|e|e.to_string())
}
#[tauri::command]
pub async fn list_orders(repo: State<'_, Arc<dyn ManagementRepository>>, customer_id: Option<String>, status: Option<String>) -> Result<Vec<crate::repository::OrderRecord>, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_orders(customer_id,status)).await
        .map_err(|e|format!("List orders task failed: {e}"))?.map_err(|e|e.to_string())
}
#[tauri::command]
pub async fn update_order(repo: State<'_, Arc<dyn ManagementRepository>>, id: String, input: OrderInput) -> Result<crate::repository::OrderRecord, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.update_order(&id,input)).await
        .map_err(|e|format!("Update order task failed: {e}"))?.map_err(|e|e.to_string())
}
#[tauri::command]
pub async fn archive_order(repo: State<'_, Arc<dyn ManagementRepository>>, id: String) -> Result<(), String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.archive_order(&id)).await
        .map_err(|e|format!("Archive order task failed: {e}"))?.map_err(|e|e.to_string())
}
#[tauri::command]
pub async fn record_payment(repo: State<'_, Arc<dyn ManagementRepository>>, input: PaymentInput) -> Result<crate::repository::PaymentRecord, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.record_payment(input)).await
        .map_err(|e|format!("Record payment task failed: {e}"))?.map_err(|e|e.to_string())
}
#[tauri::command]
pub async fn list_payments(repo: State<'_, Arc<dyn ManagementRepository>>, order_id: String) -> Result<Vec<crate::repository::PaymentRecord>, String> {
    let repo=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_payments(&order_id)).await
        .map_err(|e|format!("List payments task failed: {e}"))?.map_err(|e|e.to_string())
}
