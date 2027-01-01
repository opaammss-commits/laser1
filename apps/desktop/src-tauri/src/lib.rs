pub mod commands;
pub mod config;
pub mod money;
pub mod repository;
pub mod sidecar;

use crate::config::{resolve_data_root, DataDirectories};
use crate::repository::{AppRepository, SqliteLocalRepository};
use crate::sidecar::{SidecarLaunchSpec, SidecarSupervisor};
use std::fs::OpenOptions;
use std::io::Write;
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};
use tauri::{Manager, RunEvent};

fn write_shutdown_log_to(logs_dir: &std::path::Path, line: &str) {
    if logs_dir.is_dir() {
        let log_path = logs_dir.join("lasercalc-desktop.log");
        if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(log_path) {
            let _ = writeln!(file, "{line}");
        }
    }
}

/// Best-effort diagnostic logger for shutdown errors (zero extra dependencies).
/// Writes to stderr and appends to `<DataRoot>/logs/lasercalc-desktop.log` when available
/// (important on Windows release builds where `windows_subsystem = "windows"` detaches stderr).
/// Never panics and never blocks cleanup.
fn log_shutdown_error(message: &str) {
    let ts_ms = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or(0);
    let line = format!("[{ts_ms}] [ERROR] {message}");
    eprintln!("{line}");

    if let Ok(root) = resolve_data_root() {
        let logs_dir = DataDirectories::from_root(&root).logs_dir;
        write_shutdown_log_to(&logs_dir, &line);
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let mut builder = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init());

    // WebDriver's arbitrary-JavaScript bridge is available only in debug/test builds.
    // Release builds do not register this plugin.
    #[cfg(debug_assertions)]
    {
        builder = builder.plugin(tauri_plugin_wdio::init());
    }

    let app = builder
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
            commands::preview_dxf,
            commands::analyze_dxf,
            commands::estimate_raster_time,
            commands::pick_dxf_file,
            commands::pick_nesting_dxf_files,
            commands::inspect_nesting_file_layers,
            commands::pick_nesting_output_directory,
            commands::run_nesting_job,
            commands::cancel_nesting_job,
            commands::accept_nesting_snapshot,
            commands::get_nesting_events,
            commands::get_sidecar_status,
            commands::list_profiles,
            commands::save_profile,
            commands::delete_profile,
            commands::list_products,
            commands::create_product,
            commands::update_product,
            commands::archive_product,
            commands::list_customers,
            commands::create_customer,
            commands::update_customer,
            commands::archive_customer,
            commands::list_materials,
            commands::create_material,
            commands::create_material_with_opening_stock,
            commands::update_material,
            commands::archive_material,
            commands::record_inventory_movement,
            commands::list_orders,
            commands::create_order,
            commands::update_order,
            commands::update_order_status,
            commands::list_order_payments,
            commands::record_order_payment,
            commands::record_order_refund,
            commands::record_cash_outflow,
            commands::list_cash_outflows,
            commands::record_cash_inflow,
            commands::list_cash_inflows,
            commands::replace_order_costs,
            commands::list_order_costs,
            commands::get_financial_summary,
        ])
        .build(tauri::generate_context!())
        .expect("error while building LaserCalc desktop application");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            if let Some(supervisor) = app_handle.try_state::<Arc<SidecarSupervisor>>() {
                supervisor.shutdown();
            }
            if let Some(repository) = app_handle.try_state::<Arc<dyn AppRepository>>() {
                if let Err(err) = repository.close() {
                    log_shutdown_error(&format!(
                        "Failed to close SQLite repository cleanly during shutdown: {err}"
                    ));
                }
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shutdown_error_logger_appends_to_existing_logs_dir_without_panicking() {
        let dir = std::env::temp_dir().join(format!(
            "lasercalc-log-test-{}-{}",
            std::process::id(),
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap_or_default()
                .as_nanos()
        ));
        std::fs::create_dir_all(&dir).expect("create temp logs dir");
        write_shutdown_log_to(&dir, "[0] [ERROR] test shutdown failure");
        let content = std::fs::read_to_string(dir.join("lasercalc-desktop.log"))
            .expect("log file should be created");
        assert!(content.contains("test shutdown failure"));
        let _ = std::fs::remove_dir_all(&dir);

        // Missing directory must not panic or create unexpected folders.
        let missing = dir.join("missing");
        write_shutdown_log_to(&missing, "[0] [ERROR] ignored");
        assert!(!missing.exists());
    }
}
