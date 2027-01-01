//! Phase 0 Tauri invoke commands.

use crate::config::BootstrapConfig;
use crate::money::{MoneyAmount, WholeTomanRoundingResult};
use crate::repository::{AppRepository, PersistentProfile, Customer, CustomerUpdate, Material, MaterialUpdate, NewCustomer, NewInventoryMovement, NewMaterial, NewOrder, UpdateOrder, NewPayment, NewRefund, NewCashOutflow, NewCashInflow, NewOrderCost, OrderCost, Order, Payment, FinancialSummary, Product, NewProduct, ProductUpdate};
use crate::sidecar::{SidecarPingResult, SidecarStatus, SidecarSupervisor};
use serde_json::Value;
use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::{Arc, Mutex, OnceLock};
use std::time::Duration;
use serde::{Deserialize, Serialize};
use tauri::State;

static NESTING_FILE_TOKENS: OnceLock<Mutex<HashMap<String, PathBuf>>> = OnceLock::new();

fn nesting_file_tokens() -> &'static Mutex<HashMap<String, PathBuf>> {
    NESTING_FILE_TOKENS.get_or_init(|| Mutex::new(HashMap::new()))
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct NestingSelectedFile {
    pub file_token: String,
    pub file_name: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct NestingSelectedDirectory {
    pub directory_token: String,
    pub directory_name: String,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct NestingFileInput {
    pub file_token: String,
    pub quantity: u32,
    pub unit_override_code: Option<i32>,
}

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
pub async fn pick_nesting_dxf_files(app: tauri::AppHandle) -> Result<Vec<NestingSelectedFile>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        use tauri_plugin_dialog::DialogExt;
        #[cfg(debug_assertions)]
        if let Some(fixture_dir) = std::env::var_os("LASERCALC_NESTING_E2E_FIXTURE_DIR") {
            let fixture_dir = PathBuf::from(fixture_dir);
            let mut paths = std::fs::read_dir(&fixture_dir)
                .map_err(|error| format!("Could not read nesting E2E fixtures: {error}"))?
                .filter_map(Result::ok)
                .map(|entry| entry.path())
                .filter(|path| path.is_file() && path.extension().and_then(|value| value.to_str()).map(|value| value.eq_ignore_ascii_case("dxf")) == Some(true))
                .collect::<Vec<_>>();
            paths.sort();
            paths.retain(|path| path.file_name().and_then(|name| name.to_str()).map(|name| name.starts_with("nesting-smoke-")).unwrap_or(false));
            if !paths.is_empty() {
                let mut registry = nesting_file_tokens().lock().map_err(|_| "Nesting file registry is unavailable".to_string())?;
                if registry.len() > 500 { registry.clear(); }
                let mut records = Vec::new();
                for path in paths {
                    let canonical = path.canonicalize().map_err(|error| format!("Could not access E2E DXF fixture: {error}"))?;
                    let token = uuid::Uuid::now_v7().to_string();
                    let file_name = canonical.file_name().and_then(|value| value.to_str()).unwrap_or("fixture.dxf").to_string();
                    registry.insert(token.clone(), canonical);
                    records.push(NestingSelectedFile { file_token: token, file_name });
                }
                return Ok(records);
            }
        }
        let selected = app.dialog().file()
            .add_filter("DXF", &["dxf"])
            .blocking_pick_files();
        let Some(selected) = selected else { return Ok(Vec::new()); };
        if selected.len() > 200 {
            return Err("Select no more than 200 DXF files in one nesting job.".to_string());
        }
        let mut records = Vec::new();
        let mut registry = nesting_file_tokens().lock().map_err(|_| "Nesting file registry is unavailable".to_string())?;
        if registry.len() > 500 {
            registry.clear();
        }
        for item in selected {
            let path = item.into_path().map_err(|error| format!("Could not resolve selected DXF: {error}"))?;
            let canonical = path.canonicalize().map_err(|error| format!("Could not access selected DXF: {error}"))?;
            if !canonical.is_file() || canonical.extension().and_then(|value| value.to_str()).map(|value| value.eq_ignore_ascii_case("dxf")) != Some(true) {
                return Err("Only existing DXF files can be added to nesting.".to_string());
            }
            let token = uuid::Uuid::now_v7().to_string();
            let file_name = canonical.file_name().and_then(|value| value.to_str()).unwrap_or("drawing.dxf").to_string();
            registry.insert(token.clone(), canonical);
            records.push(NestingSelectedFile { file_token: token, file_name });
        }
        Ok(records)
    }).await.map_err(|error| format!("DXF selection task failed: {error}"))?
}

#[tauri::command]
pub async fn pick_nesting_output_directory(app: tauri::AppHandle) -> Result<Option<NestingSelectedDirectory>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        use tauri_plugin_dialog::DialogExt;
        #[cfg(debug_assertions)]
        if let Some(output_dir) = std::env::var_os("LASERCALC_NESTING_E2E_OUTPUT") {
            let canonical = PathBuf::from(output_dir).canonicalize()
                .map_err(|error| format!("Could not access E2E nesting output folder: {error}"))?;
            if canonical.is_dir() {
                let token = uuid::Uuid::now_v7().to_string();
                let directory_name = canonical.file_name().and_then(|value| value.to_str()).unwrap_or("output").to_string();
                nesting_file_tokens().lock().map_err(|_| "Nesting file registry is unavailable".to_string())?.insert(token.clone(), canonical);
                return Ok(Some(NestingSelectedDirectory { directory_token: token, directory_name }));
            }
        }
        let selected = app.dialog().file().blocking_pick_folder();
        let Some(selected) = selected else { return Ok(None); };
        let path = selected.into_path().map_err(|error| format!("Could not resolve output folder: {error}"))?;
        let canonical = path.canonicalize().map_err(|error| format!("Could not access output folder: {error}"))?;
        if !canonical.is_dir() {
            return Err("Selected output location is not a directory.".to_string());
        }
        let token = uuid::Uuid::now_v7().to_string();
        let directory_name = canonical.file_name().and_then(|value| value.to_str()).unwrap_or("output").to_string();
        nesting_file_tokens().lock().map_err(|_| "Nesting file registry is unavailable".to_string())?.insert(token.clone(), canonical);
        Ok(Some(NestingSelectedDirectory { directory_token: token, directory_name }))
    }).await.map_err(|error| format!("Output folder selection task failed: {error}"))?
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct NestingLayerInfo {
    pub layer_name: String,
    pub entity_count: usize,
}

#[tauri::command]
pub async fn inspect_nesting_file_layers(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
    file_token: String,
) -> Result<Vec<NestingLayerInfo>, String> {
    let path = {
        let registry = nesting_file_tokens().lock().map_err(|_| "Nesting file registry is unavailable".to_string())?;
        registry.get(&file_token).cloned().ok_or_else(|| "Selected DXF token is expired. Please select the file again.".to_string())?
    };
    if !path.is_file() || path.extension().and_then(|value| value.to_str()).map(|value| value.eq_ignore_ascii_case("dxf")) != Some(true) {
        return Err("Selected DXF file is no longer available.".to_string());
    }
    let sup = Arc::clone(supervisor.inner());
    let report = tauri::async_runtime::spawn_blocking(move || sup.preview_dxf(path.to_string_lossy().into_owned(), None))
        .await.map_err(|error| format!("DXF layer inspection task failed: {error}"))?
        .map_err(|error| error.to_string())?;
    if report.get("truncated").and_then(Value::as_bool).unwrap_or(false) {
        return Err("DXF is too complex for complete layer inspection. Split the file or reduce its entity count.".to_string());
    }
    let paths = report.get("paths").and_then(Value::as_array).ok_or_else(|| "DXF preview did not return layer data.".to_string())?;
    let mut counts = HashMap::<String, usize>::new();
    for item in paths {
        if let Some(layer) = item.get("layer").and_then(Value::as_str) {
            if !layer.trim().is_empty() { *counts.entry(layer.to_string()).or_default() += 1; }
        }
    }
    let mut layers = counts.into_iter().map(|(layer_name, entity_count)| NestingLayerInfo { layer_name, entity_count }).collect::<Vec<_>>();
    layers.sort_by(|a, b| a.layer_name.to_lowercase().cmp(&b.layer_name.to_lowercase()));
    if layers.is_empty() { return Err("No supported DXF paths with layer names were found.".to_string()); }
    Ok(layers)
}

#[tauri::command]
pub async fn run_nesting_job(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
    files: Vec<NestingFileInput>,
    settings: Value,
    operation_mapping: std::collections::HashMap<String, String>,
    export_enabled: bool,
    output_directory_token: Option<String>,
    job_name: Option<String>,
    export_mode: Option<String>,
    standard_cut_layer: Option<String>,
    standard_cut_color_index: Option<u16>,
    standard_engrave_layer: Option<String>,
    standard_score_layer: Option<String>,
) -> Result<Value, String> {
    if operation_mapping.is_empty()
        || operation_mapping.iter().any(|(layer, operation)| {
            layer.trim().is_empty()
                || !matches!(operation.as_str(), "CUT" | "VECTOR_ENGRAVE" | "SCORE" | "IGNORE")
        })
    {
        return Err("Map every DXF source layer explicitly to CUT, VECTOR_ENGRAVE, SCORE, or IGNORE.".to_string());
    }
    if files.is_empty() || files.len() > 200 {
        return Err("Select between 1 and 200 DXF files.".to_string());
    }
    let (rpc_files, output_directory) = {
        let registry = nesting_file_tokens().lock().map_err(|_| "Nesting file registry is unavailable".to_string())?;
        let mut rpc_files = Vec::with_capacity(files.len());
        for file in files {
            if file.quantity == 0 || file.quantity > 10000 {
                return Err("Each DXF quantity must be between 1 and 10000.".to_string());
            }
            let path = registry.get(&file.file_token).ok_or_else(|| "A selected DXF token is expired or invalid. Please select the file again.".to_string())?;
            if !path.is_file() {
                return Err("A selected DXF file is no longer available.".to_string());
            }
            rpc_files.push(serde_json::json!({
                "file_path": path.to_string_lossy(),
                "quantity": file.quantity,
                "unit_override_code": file.unit_override_code,
            }));
        }
        let output_directory = if export_enabled {
            let token = output_directory_token.as_deref().ok_or_else(|| "Choose an output folder before exporting.".to_string())?;
            let path = registry.get(token).ok_or_else(|| "Output folder token is expired or invalid. Please select the folder again.".to_string())?;
            if !path.is_dir() {
                return Err("Selected output folder is no longer available.".to_string());
            }
            Some(path.to_string_lossy().into_owned())
        } else {
            None
        };
        (rpc_files, output_directory)
    };

    let selected_mode = export_mode.unwrap_or_else(|| "preserve_source_layers_colors".to_string());
    let standard_layer_map = if selected_mode == "standardized_layers" {
        let layer = standard_cut_layer.unwrap_or_else(|| "LASER_CUT".to_string());
        let color = standard_cut_color_index.unwrap_or(1);
        let engrave_layer = standard_engrave_layer.unwrap_or_else(|| "LASER_ENGRAVE".to_string());
        let score_layer = standard_score_layer.unwrap_or_else(|| "LASER_SCORE".to_string());
        if layer.trim().is_empty() || layer.len() > 255 || engrave_layer.trim().is_empty()
            || engrave_layer.len() > 255 || score_layer.trim().is_empty() || score_layer.len() > 255
            || !(1..=255).contains(&color) {
            return Err("Standard cut layer and color are invalid.".to_string());
        }
        Some(serde_json::json!({
            "cut": {"layer": layer, "color_index": color},
            "vector_engrave": {"layer": engrave_layer, "color_index": 3},
            "score": {"layer": score_layer, "color_index": 5}
        }))
    } else {
        None
    };
    let export = if export_enabled {
        serde_json::json!({
            "enabled": true,
            "output_directory": output_directory,
            "job_name": job_name.unwrap_or_else(|| "nesting_job".to_string()),
            "mode": selected_mode,
            "standard_layer_map": standard_layer_map,
        })
    } else {
        serde_json::json!({"enabled": false})
    };
    let params = serde_json::json!({
        "schema_version": "nesting-rpc-v1",
        "operation_mapping": operation_mapping,
        "files": rpc_files,
        "settings": settings,
        "export": export,
    });
    let sup = Arc::clone(supervisor.inner());
    tauri::async_runtime::spawn_blocking(move || sup.call("nesting.run", params, Duration::from_secs(15)))
        .await.map_err(|error| format!("Nesting start task failed: {error}"))?
        .map_err(|error| error.to_string())
}

#[tauri::command]
pub async fn cancel_nesting_job(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
    job_id: String,
) -> Result<Value, String> {
    if job_id.trim().is_empty() { return Err("Nesting job ID is required.".to_string()); }
    let sup = Arc::clone(supervisor.inner());
    tauri::async_runtime::spawn_blocking(move || sup.call("job.cancel", serde_json::json!({"job_id": job_id}), Duration::from_secs(5)))
        .await.map_err(|error| format!("Nesting cancellation task failed: {error}"))?
        .map_err(|error| error.to_string())
}

#[tauri::command]
pub async fn accept_nesting_snapshot(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
    job_id: String,
    sequence: u64,
) -> Result<Value, String> {
    if job_id.trim().is_empty() || sequence == 0 {
        return Err("A valid nesting job ID and snapshot sequence are required.".to_string());
    }
    let sup = Arc::clone(supervisor.inner());
    tauri::async_runtime::spawn_blocking(move || {
        sup.call(
            "job.accept_snapshot",
            serde_json::json!({"job_id": job_id, "sequence": sequence}),
            Duration::from_secs(5),
        )
    })
    .await
    .map_err(|error| format!("Nesting snapshot acceptance task failed: {error}"))?
    .map_err(|error| error.to_string())
}

#[tauri::command]
pub fn get_nesting_events(supervisor: State<'_, Arc<SidecarSupervisor>>) -> Vec<Value> {
    supervisor.drain_notifications()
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
