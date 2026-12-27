pub mod commands;
pub mod config;
pub mod money;
pub mod repository;
pub mod sidecar;

use crate::repository::{AppRepository, SqliteLocalRepository};
use crate::sidecar::{SidecarLaunchSpec, SidecarSupervisor};
use std::sync::Arc;
use tauri::{Manager, RunEvent};

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .setup(|app| {
            // Fail startup explicitly on corrupt/inaccessible storage rather than silently
            // replacing user data with defaults.
            let repository: Arc<dyn AppRepository> = Arc::new(SqliteLocalRepository::open_default()?);
            app.manage(repository);

            let resource_dir = app.path().resource_dir().ok();
            let supervisor = match SidecarLaunchSpec::resolve_for_app(resource_dir.as_deref()) {
                Ok(spec) => Arc::new(SidecarSupervisor::new(spec)),
                Err(err) => Arc::new(SidecarSupervisor::unconfigured(err.to_string())),
            };
            app.manage(supervisor);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::get_bootstrap_info,
            commands::save_bootstrap_info,
            commands::convert_rial_to_toman,
            commands::ping_sidecar,
            commands::get_sidecar_status,
        ])
        .build(tauri::generate_context!())
        .expect("error while building LaserCalc desktop application");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            if let Some(supervisor) = app_handle.try_state::<Arc<SidecarSupervisor>>() {
                supervisor.shutdown();
            }
            if let Some(repository) = app_handle.try_state::<Arc<dyn AppRepository>>() {
                let _ = repository.close();
            }
        }
    });
}
