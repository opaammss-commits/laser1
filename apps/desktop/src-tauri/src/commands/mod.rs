//! Phase 0 Tauri invoke commands.

use crate::config::BootstrapConfig;
use crate::money::{MoneyAmount, WholeTomanRoundingResult};
use crate::repository::{AppRepository, PersistentProfile, Customer, CustomerUpdate, Material, MaterialUpdate, NewCustomer, NewInventoryMovement, NewMaterial, NewOrder, UpdateOrder, NewPayment, NewRefund, NewCashOutflow, NewCashInflow, NewOrderCost, OrderCost, Order, Payment, FinancialSummary, Product, NewProduct, ProductUpdate};
use crate::sidecar::{SidecarPingResult, SidecarStatus, SidecarSupervisor};
use serde_json::Value;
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
pub async fn estimate_raster_time(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
    job: Value,
    profile: Value,
) -> Result<Value, String> {
    let sup = Arc::clone(supervisor.inner());
    tauri::async_runtime::spawn_blocking(move || sup.estimate_raster_time(job, profile))
        .await
        .map_err(|error| format!("Raster estimation task failed: {error}"))?
        .map_err(|error| error.to_string())
}

#[tauri::command]
pub async fn pick_dxf_file(app: tauri::AppHandle) -> Result<Option<String>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        use tauri_plugin_dialog::DialogExt;

        let selected = app
            .dialog()
            .file()
            .add_filter("DXF", &["dxf"])
            .blocking_pick_file();

        let Some(selected) = selected else {
            return Ok(None);
        };
        let path = selected
            .into_path()
            .map_err(|error| format!("Could not resolve selected DXF path: {error}"))?;
        Ok(Some(path.to_string_lossy().into_owned()))
    })
    .await
    .map_err(|error| format!("DXF file picker task failed: {error}"))?
}

#[tauri::command]
pub async fn preview_dxf(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
    file_path: String,
    unit_override_code: Option<i32>,
) -> Result<Value, String> {
    let sup = Arc::clone(supervisor.inner());
    tauri::async_runtime::spawn_blocking(move || sup.preview_dxf(file_path, unit_override_code))
        .await
        .map_err(|e| format!("DXF preview task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn analyze_dxf(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
    file_path: String,
    unit_override_code: Option<i32>,
    layer_mapping: Option<std::collections::HashMap<String, String>>,
    vector_machine_profile: Option<Value>,
) -> Result<Value, String> {
    let sup = Arc::clone(supervisor.inner());
    tauri::async_runtime::spawn_blocking(move || {
        sup.analyze_dxf(
            file_path,
            unit_override_code,
            layer_mapping,
            vector_machine_profile,
        )
    })
    .await
    .map_err(|e| format!("DXF analysis task failed: {e}"))?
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
pub async fn list_profiles(repo: State<'_, Arc<dyn AppRepository>>, category: String) -> Result<Vec<PersistentProfile>, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_profiles(&category))
        .await.map_err(|e| format!("List profiles task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn save_profile(repo: State<'_, Arc<dyn AppRepository>>, profile: PersistentProfile) -> Result<(), String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.save_profile(&profile))
        .await.map_err(|e| format!("Save profile task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn delete_profile(repo: State<'_, Arc<dyn AppRepository>>, category: String, id: String) -> Result<(), String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.delete_profile(&category, &id))
        .await.map_err(|e| format!("Delete profile task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn list_products(
    repo: State<'_, Arc<dyn AppRepository>>,
    search: Option<String>,
) -> Result<Vec<Product>, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_products(search.as_deref()))
        .await.map_err(|e| format!("List products task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn create_product(
    repo: State<'_, Arc<dyn AppRepository>>,
    product: NewProduct,
) -> Result<Product, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.create_product(&product))
        .await.map_err(|e| format!("Create product task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn update_product(
    repo: State<'_, Arc<dyn AppRepository>>,
    product: ProductUpdate,
) -> Result<Product, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.update_product(&product))
        .await.map_err(|e| format!("Update product task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn archive_product(
    repo: State<'_, Arc<dyn AppRepository>>,
    id: String,
) -> Result<(), String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.archive_product(&id))
        .await.map_err(|e| format!("Archive product task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn list_customers(
    repo: State<'_, Arc<dyn AppRepository>>,
    search: Option<String>,
) -> Result<Vec<Customer>, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_customers(search.as_deref()))
        .await
        .map_err(|e| format!("List customers task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn create_customer(
    repo: State<'_, Arc<dyn AppRepository>>,
    customer: NewCustomer,
) -> Result<Customer, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.create_customer(&customer))
        .await
        .map_err(|e| format!("Create customer task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn update_customer(
    repo: State<'_, Arc<dyn AppRepository>>,
    customer: CustomerUpdate,
) -> Result<Customer, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.update_customer(&customer))
        .await
        .map_err(|e| format!("Update customer task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn archive_customer(
    repo: State<'_, Arc<dyn AppRepository>>,
    id: String,
) -> Result<(), String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.archive_customer(&id))
        .await
        .map_err(|e| format!("Archive customer task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn list_materials(
    repo: State<'_, Arc<dyn AppRepository>>,
    search: Option<String>,
) -> Result<Vec<Material>, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_materials(search.as_deref()))
        .await
        .map_err(|e| format!("List materials task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn create_material(
    repo: State<'_, Arc<dyn AppRepository>>,
    material: NewMaterial,
) -> Result<Material, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.create_material(&material))
        .await
        .map_err(|e| format!("Create material task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn create_material_with_opening_stock(
    repo: State<'_, Arc<dyn AppRepository>>,
    material: NewMaterial,
    opening_stock_milli: i64,
    note: Option<String>,
) -> Result<Material, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || {
        repo.create_material_with_opening_stock(&material, opening_stock_milli, note.as_deref())
    })
    .await
    .map_err(|e| format!("Create material with opening stock task failed: {e}"))?
    .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn update_material(
    repo: State<'_, Arc<dyn AppRepository>>,
    material: MaterialUpdate,
) -> Result<Material, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.update_material(&material))
        .await
        .map_err(|e| format!("Update material task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn archive_material(
    repo: State<'_, Arc<dyn AppRepository>>,
    id: String,
) -> Result<(), String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.archive_material(&id))
        .await
        .map_err(|e| format!("Archive material task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn record_inventory_movement(
    repo: State<'_, Arc<dyn AppRepository>>,
    movement: NewInventoryMovement,
) -> Result<Material, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.record_inventory_movement(&movement))
        .await
        .map_err(|e| format!("Record inventory movement task failed: {e}"))?
        .map_err(|e| e.to_string())
}


#[tauri::command]
pub async fn list_orders(
    repo: State<'_, Arc<dyn AppRepository>>,
    search: Option<String>,
) -> Result<Vec<Order>, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_orders(search.as_deref()))
        .await.map_err(|e| format!("List orders task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn create_order(
    repo: State<'_, Arc<dyn AppRepository>>,
    order: NewOrder,
) -> Result<Order, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.create_order(&order))
        .await.map_err(|e| format!("Create order task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn update_order(
    repo: State<'_, Arc<dyn AppRepository>>,
    order: UpdateOrder,
) -> Result<Order, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.update_order(&order))
        .await.map_err(|e| format!("Update order task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn update_order_status(
    repo: State<'_, Arc<dyn AppRepository>>,
    id: String,
    status: String,
) -> Result<Order, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.update_order_status(&id, &status))
        .await.map_err(|e| format!("Update order status task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn list_order_payments(
    repo: State<'_, Arc<dyn AppRepository>>,
    order_id: String,
) -> Result<Vec<Payment>, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_order_payments(&order_id))
        .await.map_err(|e| format!("List order payments task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn record_order_payment(
    repo: State<'_, Arc<dyn AppRepository>>,
    payment: NewPayment,
) -> Result<Order, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.record_order_payment(&payment))
        .await.map_err(|e| format!("Record order payment task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn record_order_refund(
    repo: State<'_, Arc<dyn AppRepository>>,
    refund: NewRefund,
) -> Result<Order, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.record_order_refund(&refund))
        .await
        .map_err(|e| format!("Record order refund task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn record_cash_outflow(
    repo: State<'_, Arc<dyn AppRepository>>,
    outflow: NewCashOutflow,
) -> Result<Payment, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.record_cash_outflow(&outflow))
        .await.map_err(|e| format!("Record cash outflow task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn list_cash_outflows(
    repo: State<'_, Arc<dyn AppRepository>>,
) -> Result<Vec<Payment>, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_cash_outflows())
        .await.map_err(|e| format!("List cash outflows task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn get_financial_summary(
    repo: State<'_, Arc<dyn AppRepository>>,
) -> Result<FinancialSummary, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.get_financial_summary())
        .await.map_err(|e| format!("Load financial summary task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn record_cash_inflow(
    repo: State<'_, Arc<dyn AppRepository>>,
    inflow: NewCashInflow,
) -> Result<Payment, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.record_cash_inflow(&inflow))
        .await.map_err(|e| format!("Record cash inflow task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn list_cash_inflows(
    repo: State<'_, Arc<dyn AppRepository>>,
) -> Result<Vec<Payment>, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_cash_inflows())
        .await.map_err(|e| format!("List cash inflows task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn replace_order_costs(
    repo: State<'_, Arc<dyn AppRepository>>,
    order_id: String,
    costs: Vec<NewOrderCost>,
) -> Result<Vec<OrderCost>, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.replace_order_costs(&order_id, &costs))
        .await.map_err(|e| format!("Save order costs task failed: {e}"))?
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn list_order_costs(
    repo: State<'_, Arc<dyn AppRepository>>,
    order_id: String,
) -> Result<Vec<OrderCost>, String> {
    let repo = Arc::clone(repo.inner());
    tauri::async_runtime::spawn_blocking(move || repo.list_order_costs(&order_id))
        .await.map_err(|e| format!("List order costs task failed: {e}"))?
        .map_err(|e| e.to_string())
}
