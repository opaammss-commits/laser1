//! Phase 0 Tauri invoke commands.

pub mod inventory_finance;

use crate::config::BootstrapConfig;
use crate::money::{MoneyAmount, WholeTomanRoundingResult};
use crate::repository::{AppRepository, CustomerInput, ManagementRepository, OrderInput, PaymentInput, ProductInput};
use crate::sidecar::{SidecarPingResult, SidecarStatus, SidecarSupervisor};
use std::sync::Arc;
use tauri::State;

#[tauri::command]
pub async fn get_bootstrap_info(repo: State<'_, Arc<dyn AppRepository>>) -> Result<BootstrapConfig, String> {
 let repo=Arc::clone(repo.inner()); tauri::async_runtime::spawn_blocking(move||repo.load_bootstrap_config()).await.map_err(|e|format!("Load bootstrap config task failed: {e}"))?.map_err(|e|e.to_string())
}
#[tauri::command]
pub async fn save_bootstrap_info(repo: State<'_, Arc<dyn AppRepository>>,config:BootstrapConfig)->Result<BootstrapConfig,String>{
 let repo=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||{repo.save_bootstrap_config(&config)?;repo.load_bootstrap_config()}).await.map_err(|e|format!("Save bootstrap config task failed: {e}"))?.map_err(|e|e.to_string())
}
#[tauri::command]
pub fn convert_rial_to_toman(rial_str:String)->Result<WholeTomanRoundingResult,String>{let rial=rial_str.parse::<i64>().map_err(|_|"Invalid signed 64-bit integer Rial string".to_string())?;MoneyAmount::from_rial(rial).round_to_whole_toman().map_err(|e|e.to_string())}
#[tauri::command]
pub async fn ping_sidecar(supervisor:State<'_,Arc<SidecarSupervisor>>)->Result<SidecarPingResult,String>{let s=Arc::clone(supervisor.inner());tauri::async_runtime::spawn_blocking(move||s.ping()).await.map_err(|e|format!("Sidecar ping task failed: {e}"))?.map_err(|e|e.to_string())}
#[tauri::command]
pub async fn get_sidecar_status(supervisor:State<'_,Arc<SidecarSupervisor>>)->Result<SidecarStatus,String>{let s=Arc::clone(supervisor.inner());tauri::async_runtime::spawn_blocking(move||s.status()).await.map_err(|e|format!("Sidecar status task failed: {e}"))}
#[tauri::command] pub async fn create_customer(repo:State<'_,Arc<dyn ManagementRepository>>,input:CustomerInput)->Result<crate::repository::CustomerRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.create_customer(input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn get_customer(repo:State<'_,Arc<dyn ManagementRepository>>,id:String)->Result<Option<crate::repository::CustomerRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.get_customer(&id)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn list_customers(repo:State<'_,Arc<dyn ManagementRepository>>,include_archived:bool)->Result<Vec<crate::repository::CustomerRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.list_customers(include_archived)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn update_customer(repo:State<'_,Arc<dyn ManagementRepository>>,id:String,input:CustomerInput)->Result<crate::repository::CustomerRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.update_customer(&id,input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn archive_customer(repo:State<'_,Arc<dyn ManagementRepository>>,id:String)->Result<(),String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.archive_customer(&id)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn create_product(repo:State<'_,Arc<dyn ManagementRepository>>,input:ProductInput)->Result<crate::repository::ProductRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.create_product(input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn get_product(repo:State<'_,Arc<dyn ManagementRepository>>,id:String)->Result<Option<crate::repository::ProductRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.get_product(&id)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn list_products(repo:State<'_,Arc<dyn ManagementRepository>>,include_archived:bool)->Result<Vec<crate::repository::ProductRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.list_products(include_archived)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn update_product(repo:State<'_,Arc<dyn ManagementRepository>>,id:String,input:ProductInput)->Result<crate::repository::ProductRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.update_product(&id,input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn archive_product(repo:State<'_,Arc<dyn ManagementRepository>>,id:String)->Result<(),String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.archive_product(&id)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn create_order(repo:State<'_,Arc<dyn ManagementRepository>>,input:OrderInput)->Result<crate::repository::OrderRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.create_order(input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn get_order(repo:State<'_,Arc<dyn ManagementRepository>>,id:String)->Result<Option<crate::repository::OrderRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.get_order(&id)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn list_orders(repo:State<'_,Arc<dyn ManagementRepository>>,customer_id:Option<String>,status:Option<String>)->Result<Vec<crate::repository::OrderRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.list_orders(customer_id,status)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn update_order(repo:State<'_,Arc<dyn ManagementRepository>>,id:String,input:OrderInput)->Result<crate::repository::OrderRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.update_order(&id,input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn archive_order(repo:State<'_,Arc<dyn ManagementRepository>>,id:String)->Result<(),String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.archive_order(&id)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn record_payment(repo:State<'_,Arc<dyn ManagementRepository>>,input:PaymentInput)->Result<crate::repository::PaymentRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.record_payment(input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn list_payments(repo:State<'_,Arc<dyn ManagementRepository>>,order_id:String)->Result<Vec<crate::repository::PaymentRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.list_payments(&order_id)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}

#[tauri::command] pub async fn transition_order_status(repo:State<'_,Arc<dyn ManagementRepository>>,id:String,status:String)->Result<crate::repository::OrderRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.transition_order_status(&id,status)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
