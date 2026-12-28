//! Phase 0 Tauri invoke commands.

use crate::config::BootstrapConfig;
use crate::money::{MoneyAmount, WholeTomanRoundingResult};
use crate::repository::AppRepository;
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
pub async fn analyze_dxf(
    supervisor: State<'_, Arc<SidecarSupervisor>>,
    file_path: String,
    unit_override_code: Option<i32>,
) -> Result<Value, String> {
    let sup = Arc::clone(supervisor.inner());
    tauri::async_runtime::spawn_blocking(move || {
        sup.analyze_dxf(file_path, unit_override_code)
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
