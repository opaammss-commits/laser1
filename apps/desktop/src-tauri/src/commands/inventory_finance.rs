use crate::repository::{InventoryFinanceRepository,MaterialInput,InventoryMovementInput,PricingRateInput,FinancialTransactionInput};
use std::sync::Arc;
use tauri::State;
#[tauri::command] pub async fn create_material(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,input:MaterialInput)->Result<crate::repository::MaterialRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.create_material(input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn list_materials(repo:State<'_,Arc<dyn InventoryFinanceRepository>>)->Result<Vec<crate::repository::MaterialRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.list_materials()).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn set_material_active(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,id:String,active:bool)->Result<(),String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.set_material_active(&id,active)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn record_inventory_movement(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,input:InventoryMovementInput)->Result<crate::repository::InventoryMovementRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.record_inventory_movement(input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn list_inventory_movements(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,material_id:String)->Result<Vec<crate::repository::InventoryMovementRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.list_inventory_movements(&material_id)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn set_pricing_rate(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,input:PricingRateInput)->Result<crate::repository::PricingRateRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.set_pricing_rate(input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn list_pricing_rates(repo:State<'_,Arc<dyn InventoryFinanceRepository>>)->Result<Vec<crate::repository::PricingRateRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.list_pricing_rates()).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn record_financial_transaction(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,input:FinancialTransactionInput)->Result<crate::repository::FinancialTransactionRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.record_financial_transaction(input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn list_financial_transactions(repo:State<'_,Arc<dyn InventoryFinanceRepository>>)->Result<Vec<crate::repository::FinancialTransactionRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.list_financial_transactions()).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn financial_summary(repo:State<'_,Arc<dyn InventoryFinanceRepository>>)->Result<crate::repository::FinancialSummary,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.financial_summary()).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}

#[tauri::command] pub async fn create_order_cost(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,input:crate::repository::OrderCostInput)->Result<crate::repository::OrderCostRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.create_order_cost(input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn list_order_costs(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,order_id:String)->Result<Vec<crate::repository::OrderCostRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.list_order_costs(&order_id)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn customer_balances(repo:State<'_,Arc<dyn InventoryFinanceRepository>>)->Result<Vec<crate::repository::CustomerBalanceRecord>,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.customer_balances()).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}
#[tauri::command] pub async fn profit_loss_report(repo:State<'_,Arc<dyn InventoryFinanceRepository>>)->Result<crate::repository::ProfitLossReport,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.profit_loss_report()).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}

#[tauri::command] pub async fn update_material(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,id:String,input:MaterialInput)->Result<crate::repository::MaterialRecord,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.update_material(&id,input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}

#[tauri::command] pub async fn calculate_manual_price(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,input:crate::repository::ManualPriceInput)->Result<crate::repository::ManualPriceEstimate,String>{let r=Arc::clone(repo.inner());tauri::async_runtime::spawn_blocking(move||r.calculate_manual_price(input)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())}

#[tauri::command]
pub async fn financial_summary_for_period(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,range:crate::repository::ReportDateRange)->Result<crate::repository::FinancialSummary,String>{
    let r=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move||r.financial_summary_for_period(range)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())
}
#[tauri::command]
pub async fn profit_loss_report_for_period(repo:State<'_,Arc<dyn InventoryFinanceRepository>>,range:crate::repository::ReportDateRange)->Result<crate::repository::ProfitLossReport,String>{
    let r=Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move||r.profit_loss_report_for_period(range)).await.map_err(|e|e.to_string())?.map_err(|e|e.to_string())
}
