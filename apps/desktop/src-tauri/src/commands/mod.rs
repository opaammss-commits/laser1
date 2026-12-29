//! Phase 0 Tauri invoke commands.

use crate::config::BootstrapConfig;
use crate::money::{MoneyAmount, WholeTomanRoundingResult};
use crate::repository::{AppRepository, PersistentProfile};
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
pub async fn preview_dxf(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
    file_path: String,
    unit_override_code: Option<i32>,
) -> Result<Value, String> {
    let sup = Arc::clone(supervisor.inner());
    tauri::async_runtime::spawn_blocking(move || {
        sup.preview_dxf(file_path, unit_override_code)
    })
    .await
    .map_err(|e| format!("DXF preview task failed: {e}"))?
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
