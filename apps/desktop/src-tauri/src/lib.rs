pub mod commands;
pub mod config;
pub mod money;
pub mod repository;
pub mod sidecar;

use crate::config::{resolve_data_root, DataDirectories};
use crate::repository::{AppRepository, InventoryFinanceRepository, ManagementRepository, SqliteLocalRepository};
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
    let app = tauri::Builder::default()
        .setup(|app| {
            // Fail startup explicitly on corrupt/inaccessible storage rather than silently
            // replacing user data with defaults.
            let sqlite_repository = Arc::new(SqliteLocalRepository::open_default()?);
            let repository: Arc<dyn AppRepository> = sqlite_repository.clone();
            let management_repository: Arc<dyn ManagementRepository> = sqlite_repository.clone();
            let inventory_finance_repository: Arc<dyn InventoryFinanceRepository> = sqlite_repository;
            app.manage(repository);
            app.manage(management_repository);
            app.manage(inventory_finance_repository);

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
            commands::create_customer,
            commands::get_customer,
            commands::list_customers,
            commands::update_customer,
            commands::archive_customer,
            commands::create_product,
            commands::get_product,
            commands::list_products,
            commands::update_product,
            commands::archive_product,
            commands::create_order,
            commands::get_order,
            commands::list_orders,
            commands::update_order,
            commands::archive_order,
            commands::transition_order_status,
            commands::record_payment,
            commands::list_payments,
            commands::inventory_finance::create_material,
            commands::inventory_finance::list_materials,
            commands::inventory_finance::set_material_active,
            commands::inventory_finance::update_material,
            commands::inventory_finance::record_inventory_movement,
            commands::inventory_finance::list_inventory_movements,
            commands::inventory_finance::set_pricing_rate,
            commands::inventory_finance::list_pricing_rates,
            commands::inventory_finance::record_financial_transaction,
            commands::inventory_finance::list_financial_transactions,
            commands::inventory_finance::financial_summary,
            commands::inventory_finance::financial_summary_for_period,
            commands::inventory_finance::create_order_cost,
            commands::inventory_finance::list_order_costs,
            commands::inventory_finance::customer_balances,
            commands::inventory_finance::profit_loss_report,
            commands::inventory_finance::profit_loss_report_for_period,
            commands::inventory_finance::calculate_manual_price,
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
