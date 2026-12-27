pub mod commands;
pub mod config;
pub mod money;
pub mod repository;
pub mod sidecar;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            commands::get_bootstrap_info,
            commands::convert_rial_to_toman,
        ])
        .run(tauri::generate_context!())
        .expect("error while running LaserCalc desktop application");
}
