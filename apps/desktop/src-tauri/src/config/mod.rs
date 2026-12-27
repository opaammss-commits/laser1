//! Separation of read-only application binaries from mutable user `<DataRoot>`.

use serde::{Deserialize, Serialize};
use std::io;
use std::path::{Path, PathBuf};

pub const BOOTSTRAP_SCHEMA_VERSION: u32 = 1;
pub const DB_FILENAME: &str = "lasercalc.sqlite3";

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BootstrapConfig {
    pub schema_version: u32,
    pub data_root_path: String,
    pub preferred_locale: String,
    pub preferred_calendar: String,
    pub preferred_currency: String,
    pub preferred_theme: String,
}

impl BootstrapConfig {
    pub fn for_data_root(root: &Path) -> Self {
        Self {
            schema_version: BOOTSTRAP_SCHEMA_VERSION,
            data_root_path: root.to_string_lossy().to_string(),
            preferred_locale: "fa-IR".to_string(),
            preferred_calendar: "jalali".to_string(),
            preferred_currency: "IRT".to_string(),
            preferred_theme: "dark".to_string(),
        }
    }

    /// Validates configuration fields against `packages/contracts/schemas/bootstrap_config.schema.json`.
    pub fn validate(&self) -> Result<(), String> {
        if self.schema_version != BOOTSTRAP_SCHEMA_VERSION {
            return Err(format!(
                "Unsupported bootstrap schema_version {}: expected {BOOTSTRAP_SCHEMA_VERSION}",
                self.schema_version
            ));
        }
        if self.data_root_path.trim().is_empty() {
            return Err("data_root_path must not be empty".to_string());
        }
        if self.preferred_locale != "fa-IR" {
            return Err(format!(
                "Invalid preferred_locale '{}': expected 'fa-IR'",
                self.preferred_locale
            ));
        }
        if !matches!(self.preferred_calendar.as_str(), "jalali" | "gregorian") {
            return Err(format!(
                "Invalid preferred_calendar '{}': expected 'jalali' or 'gregorian'",
                self.preferred_calendar
            ));
        }
        if !matches!(self.preferred_currency.as_str(), "IRT" | "IRR") {
            return Err(format!(
                "Invalid preferred_currency '{}': expected 'IRT' or 'IRR'",
                self.preferred_currency
            ));
        }
        if !matches!(self.preferred_theme.as_str(), "dark" | "light") {
            return Err(format!(
                "Invalid preferred_theme '{}': expected 'dark' or 'light'",
                self.preferred_theme
            ));
        }
        Ok(())
    }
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

    pub fn db_path(&self) -> PathBuf {
        self.db_dir.join(DB_FILENAME)
    }

    pub fn ensure_exists(&self) -> io::Result<()> {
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
        Self::for_data_root(&default_data_root())
    }
}

/// Resolves the persistent user `<DataRoot>` directory.
///
/// Never falls back to a temporary directory. On Windows, uses `%LOCALAPPDATA%\LaserCalc`
/// (or `%USERPROFILE%\AppData\Local\LaserCalc` if `LOCALAPPDATA` is unset).
pub fn resolve_data_root() -> io::Result<PathBuf> {
    #[cfg(windows)]
    {
        if let Some(local_app_data) = non_empty_absolute_env("LOCALAPPDATA") {
            return Ok(local_app_data.join("LaserCalc"));
        }
        if let Some(user_profile) = non_empty_absolute_env("USERPROFILE") {
            return Ok(user_profile.join("AppData").join("Local").join("LaserCalc"));
        }
        return Err(io::Error::new(
            io::ErrorKind::NotFound,
            "Persistent Windows data directory unavailable: LOCALAPPDATA and USERPROFILE are unset or invalid",
        ));
    }
    #[cfg(not(windows))]
    {
        if let Some(xdg_data) = non_empty_absolute_env("XDG_DATA_HOME") {
            return Ok(xdg_data.join("lasercalc"));
        }
        if let Some(home) = non_empty_absolute_env("HOME") {
            return Ok(home.join(".local").join("share").join("lasercalc"));
        }
        Err(io::Error::new(
            io::ErrorKind::NotFound,
            "Persistent user data directory unavailable: XDG_DATA_HOME and HOME are unset or invalid",
        ))
    }
}

fn non_empty_absolute_env(key: &str) -> Option<PathBuf> {
    let val = std::env::var_os(key)?;
    if val.is_empty() {
        return None;
    }
    let path = PathBuf::from(val);
    if path.is_absolute() {
        Some(path)
    } else {
        None
    }
}

pub fn default_data_root() -> PathBuf {
    resolve_data_root().unwrap_or_else(|_| PathBuf::from("LaserCalcData"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bootstrap_config_validation_matches_schema() {
        let valid = BootstrapConfig::for_data_root(Path::new("/data/lasercalc"));
        assert!(valid.validate().is_ok());

        let mut bad_ver = valid.clone();
        bad_ver.schema_version = 2;
        assert!(bad_ver.validate().is_err());

        let mut bad_currency = valid.clone();
        bad_currency.preferred_currency = "USD".to_string();
        assert!(bad_currency.validate().is_err());

        let mut bad_calendar = valid.clone();
        bad_calendar.preferred_calendar = "lunar".to_string();
        assert!(bad_calendar.validate().is_err());

        let mut bad_theme = valid.clone();
        bad_theme.preferred_theme = "sepia".to_string();
        assert!(bad_theme.validate().is_err());

        let mut empty_root = valid;
        empty_root.data_root_path = "   ".to_string();
        assert!(empty_root.validate().is_err());
    }

    #[test]
    fn db_path_lives_under_db_subdirectory() {
        let root = Path::new("C:\\Users\\Demo\\AppData\\Local\\LaserCalc");
        let dirs = DataDirectories::from_root(root);
        assert_eq!(dirs.db_path(), root.join("db").join(DB_FILENAME));
    }
}
