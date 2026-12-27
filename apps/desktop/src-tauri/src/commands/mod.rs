//! Phase 0 Tauri invoke commands.

use crate::config::BootstrapConfig;
use crate::money::{MoneyAmount, WholeTomanRoundingResult};

#[tauri::command]
pub fn get_bootstrap_info() -> BootstrapConfig {
    BootstrapConfig::default()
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
