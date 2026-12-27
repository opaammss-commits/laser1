//! Separation of read-only application binaries from mutable user `<DataRoot>`.

use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BootstrapConfig {
    pub schema_version: u32,
    pub data_root_path: String,
    pub preferred_locale: String,
    pub preferred_calendar: String,
    pub preferred_currency: String,
    pub preferred_theme: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DataDirectories {
    pub root: PathBuf,
    pub db_dir: PathBuf,
    pub vault_dir: PathBuf,
    pub backups_dir: PathBuf,
    pub exports_dir: PathBuf,
    pub logs_dir: PathBuf,
    pub cache_dir: PathBuf,
}

impl DataDirectories {
    pub fn from_root(root: &Path) -> Self {
        Self {
            root: root.to_path_buf(),
            db_dir: root.join("db"),
            vault_dir: root.join("vault"),
            backups_dir: root.join("backups"),
            exports_dir: root.join("exports"),
            logs_dir: root.join("logs"),
            cache_dir: root.join("cache"),
        }
    }

    pub fn ensure_exists(&self) -> std::io::Result<()> {
        for dir in [
            &self.root,
            &self.db_dir,
            &self.vault_dir,
            &self.backups_dir,
            &self.exports_dir,
            &self.logs_dir,
            &self.cache_dir,
        ] {
            std::fs::create_dir_all(dir)?;
        }
        Ok(())
    }
}

impl Default for BootstrapConfig {
    fn default() -> Self {
        Self {
            schema_version: 1,
            data_root_path: default_data_root().to_string_lossy().to_string(),
            preferred_locale: "fa-IR".to_string(),
            preferred_calendar: "jalali".to_string(),
            preferred_currency: "IRT".to_string(),
            preferred_theme: "dark".to_string(),
        }
    }
}

pub fn default_data_root() -> PathBuf {
    #[cfg(windows)]
    {
        if let Ok(local_app_data) = std::env::var("LOCALAPPDATA") {
            return PathBuf::from(local_app_data).join("LaserCalc");
        }
    }
    std::env::temp_dir().join("LaserCalc")
}
