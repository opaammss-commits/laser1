//! Embedded SQLite local persistence implementation (`rusqlite` with bundled SQLite 3).
//!
//! Guarantees:
//! - Database file resides under `<DataRoot>/db/lasercalc.sqlite3` (never temp dirs in production).
//! - Explicit versioned migrations with `schema_migrations` table and `PRAGMA user_version`.
//! - Transactional writes and strict parameterized queries.
//! - Explicit error handling: corrupt files or unsupported schema versions are NEVER deleted,
//!   truncated, or silently replaced with defaults.
//! - Clean connection closure via `close()` and `Drop`.
//! - Zero floating-point columns anywhere in the schema.

use super::{AppRepository, RepoError};
use crate::config::{resolve_data_root, BootstrapConfig, DataDirectories};
use rusqlite::{params, Connection, ErrorCode, OptionalExtension};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::Duration;

pub const CURRENT_SCHEMA_VERSION: i64 = 2;
const BUSY_TIMEOUT: Duration = Duration::from_secs(5);

struct Migration {
    version: i64,
    name: &'static str,
    sql: &'static str,
}

const MIGRATIONS: &[Migration] = &[Migration {
    version: 1,
    name: "initial_bootstrap_config",
    sql: "
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version     INTEGER PRIMARY KEY NOT NULL,
            name        TEXT    NOT NULL,
            applied_at  TEXT    NOT NULL
        );

        CREATE TABLE IF NOT EXISTS bootstrap_config (
            id                  INTEGER PRIMARY KEY NOT NULL CHECK (id = 1),
            schema_version      INTEGER NOT NULL CHECK (schema_version = 1),
            data_root_path      TEXT    NOT NULL CHECK (length(trim(data_root_path)) > 0),
            preferred_locale    TEXT    NOT NULL CHECK (preferred_locale IN ('fa-IR')),
            preferred_calendar  TEXT    NOT NULL CHECK (preferred_calendar IN ('jalali', 'gregorian')),
            preferred_currency  TEXT    NOT NULL CHECK (preferred_currency IN ('IRT', 'IRR')),
            preferred_theme     TEXT    NOT NULL CHECK (preferred_theme IN ('dark', 'light')),
            updated_at          TEXT    NOT NULL
        );
    ",
}, Migration {
    version: 2,
    name: "persistent_machine_material_profiles",
    sql: "
        CREATE TABLE IF NOT EXISTS profiles (
            id TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 80),
            category TEXT NOT NULL CHECK (category IN ('machine', 'material')),
            name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 120),
            payload_json TEXT NOT NULL CHECK (json_valid(payload_json) AND json_type(payload_json) = 'object'),
            is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_profiles_category_name ON profiles(category, name COLLATE NOCASE);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_one_default_per_category
            ON profiles(category) WHERE is_default = 1;
    ",
}];

pub struct SqliteLocalRepository {
    db_path: PathBuf,
    conn: Mutex<Option<Connection>>,
}

impl SqliteLocalRepository {
    /// Opens the persistent SQLite database at the OS user's resolved `<DataRoot>`.
    pub fn open_default() -> Result<Self, RepoError> {
        let root = resolve_data_root().map_err(|e| RepoError::DataRootUnavailable(e.to_string()))?;
        Self::open_in_data_root(&root)
    }

    /// Creates `<DataRoot>` subdirectories if missing and opens `<DataRoot>/db/lasercalc.sqlite3`.
    pub fn open_in_data_root(data_root: &Path) -> Result<Self, RepoError> {
        let dirs = DataDirectories::from_root(data_root);
        dirs.ensure_exists().map_err(|e| {
            RepoError::Storage(format!(
                "Failed to create data directories under '{}': {e}",
                data_root.display()
            ))
        })?;
        let db_path = dirs.db_path();
        Self::open_at_path(&db_path, data_root)
    }

    /// Opens (or initializes) a SQLite database at `db_path`, seeding `data_root` only on initial v0->v1 setup.
    pub fn open_at_path(db_path: &Path, data_root: &Path) -> Result<Self, RepoError> {
        let mut conn = Connection::open(db_path).map_err(|e| map_sqlite_error(db_path, e))?;
        configure_connection_readonly(&conn, db_path)?;
        verify_integrity(&conn, db_path)?;
        let initial_version = read_current_schema_version(&conn, db_path)?;
        configure_wal_durability(&conn, db_path)?;
        migrate_and_seed(&mut conn, db_path, data_root, initial_version)?;

        Ok(Self {
            db_path: db_path.to_path_buf(),
            conn: Mutex::new(Some(conn)),
        })
    }

    pub fn db_path(&self) -> &Path {
        &self.db_path
    }

    /// Explicitly closes the underlying SQLite connection and surfaces any close error.
    pub fn close_connection(&self) -> Result<(), RepoError> {
        let maybe_conn = self
            .conn
            .lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?
            .take();

        if let Some(conn) = maybe_conn {
            conn.close().map_err(|(_conn, err)| {
                RepoError::Storage(format!(
                    "Failed to close SQLite database '{}': {err}",
                    self.db_path.display()
                ))
            })?;
        }
        Ok(())
    }
}

impl AppRepository for SqliteLocalRepository {
    fn load_bootstrap_config(&self) -> Result<BootstrapConfig, RepoError> {
        let guard = self
            .conn
            .lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;

        let row = conn
            .query_row(
                "SELECT schema_version, data_root_path, preferred_locale, preferred_calendar, preferred_currency, preferred_theme
                 FROM bootstrap_config
                 WHERE id = 1",
                [],
                |r| {
                    let schema_ver: i64 = r.get(0)?;
                    let schema_version = u32::try_from(schema_ver).map_err(|_| {
                        rusqlite::Error::IntegralValueOutOfRange(0, schema_ver)
                    })?;
                    Ok(BootstrapConfig {
                        schema_version,
                        data_root_path: r.get(1)?,
                        preferred_locale: r.get(2)?,
                        preferred_calendar: r.get(3)?,
                        preferred_currency: r.get(4)?,
                        preferred_theme: r.get(5)?,
                    })
                },
            )
            .optional()
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;

        let config = row.ok_or(RepoError::MissingConfig)?;
        config.validate().map_err(RepoError::InvalidConfig)?;
        Ok(config)
    }

    fn save_bootstrap_config(&self, config: &BootstrapConfig) -> Result<(), RepoError> {
        config.validate().map_err(RepoError::InvalidConfig)?;

        let mut guard = self
            .conn
            .lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;

        let tx = conn
            .transaction()
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;

        let affected = tx
            .execute(
                "INSERT INTO bootstrap_config (
                    id,
                    schema_version,
                    data_root_path,
                    preferred_locale,
                    preferred_calendar,
                    preferred_currency,
                    preferred_theme,
                    updated_at
                ) VALUES (1, ?1, ?2, ?3, ?4, ?5, ?6, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                ON CONFLICT(id) DO UPDATE SET
                    schema_version     = excluded.schema_version,
                    data_root_path     = excluded.data_root_path,
                    preferred_locale   = excluded.preferred_locale,
                    preferred_calendar = excluded.preferred_calendar,
                    preferred_currency = excluded.preferred_currency,
                    preferred_theme    = excluded.preferred_theme,
                    updated_at         = excluded.updated_at",
                params![
                    i64::from(config.schema_version),
                    config.data_root_path,
                    config.preferred_locale,
                    config.preferred_calendar,
                    config.preferred_currency,
                    config.preferred_theme,
                ],
            )
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;

        if affected != 1 {
            return Err(RepoError::Storage(format!(
                "Expected 1 row updated in bootstrap_config, got {affected}"
            )));
        }

        tx.commit()
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(())
    }

    fn list_profiles(&self, category: &str) -> Result<Vec<super::PersistentProfile>, RepoError> {
        validate_profile_category(category)?;
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".into()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let mut stmt = conn.prepare("SELECT id, category, name, payload_json, is_default FROM profiles WHERE category = ?1 ORDER BY is_default DESC, name COLLATE NOCASE, id")
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let rows = stmt.query_map([category], |row| {
            let raw: String = row.get(3)?;
            let payload = serde_json::from_str(&raw).map_err(|e| rusqlite::Error::FromSqlConversionFailure(3, rusqlite::types::Type::Text, Box::new(e)))?;
            Ok(super::PersistentProfile { id: row.get(0)?, category: row.get(1)?, name: row.get(2)?, payload, is_default: row.get::<_, i64>(4)? == 1 })
        }).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        rows.collect::<Result<Vec<_>, _>>().map_err(|e| map_sqlite_error(&self.db_path, e))
    }

    fn save_profile(&self, profile: &super::PersistentProfile) -> Result<(), RepoError> {
        validate_profile(profile)?;
        let payload = serde_json::to_string(&profile.payload).map_err(|e| RepoError::InvalidConfig(format!("Invalid profile payload: {e}")))?;
        let mut guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".into()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if profile.is_default {
            tx.execute("UPDATE profiles SET is_default = 0, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE category = ?1 AND is_default = 1", [profile.category.as_str()])
                .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        }
        let affected = tx.execute(
            "INSERT INTO profiles (id, category, name, payload_json, is_default, created_at, updated_at)
             VALUES (?1, ?2, ?3, ?4, ?5, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
             ON CONFLICT(id) DO UPDATE SET name=excluded.name, payload_json=excluded.payload_json, is_default=excluded.is_default, updated_at=excluded.updated_at
             WHERE profiles.category = excluded.category",
            params![profile.id, profile.category, profile.name.trim(), payload, if profile.is_default { 1i64 } else { 0i64 }],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if affected != 1 {
            return Err(RepoError::InvalidConfig(
                "Profile id already belongs to a different category".into(),
            ));
        }
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))
    }

    fn delete_profile(&self, category: &str, id: &str) -> Result<(), RepoError> {
        validate_profile_category(category)?;
        if id.trim().is_empty() || id.len() > 80 { return Err(RepoError::InvalidConfig("Profile id must contain 1 to 80 characters".into())); }
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".into()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let affected = conn.execute("DELETE FROM profiles WHERE category = ?1 AND id = ?2", params![category, id])
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if affected == 0 { return Err(RepoError::InvalidConfig("Profile not found".into())); }
        Ok(())
    }

    fn close(&self) -> Result<(), RepoError> {
        self.close_connection()
    }
}

impl Drop for SqliteLocalRepository {
    fn drop(&mut self) {
        if let Ok(mut guard) = self.conn.lock() {
            if let Some(conn) = guard.take() {
                let _ = conn.close();
            }
        }
    }
}

fn configure_connection_readonly(conn: &Connection, db_path: &Path) -> Result<(), RepoError> {
    conn.busy_timeout(BUSY_TIMEOUT)
        .map_err(|e| map_sqlite_error(db_path, e))?;
    conn.pragma_update(None, "foreign_keys", 1i64)
        .map_err(|e| map_sqlite_error(db_path, e))?;
    Ok(())
}

fn configure_wal_durability(conn: &Connection, db_path: &Path) -> Result<(), RepoError> {
    conn.pragma_update(None, "synchronous", "FULL")
        .map_err(|e| map_sqlite_error(db_path, e))?;
    // PRAGMA journal_mode returns the resulting mode string, so query_row is required.
    let _mode: String = conn
        .query_row("PRAGMA journal_mode = WAL;", [], |row| row.get(0))
        .map_err(|e| map_sqlite_error(db_path, e))?;
    Ok(())
}

fn verify_integrity(conn: &Connection, db_path: &Path) -> Result<(), RepoError> {
    let status: String = conn
        .query_row("PRAGMA quick_check(1);", [], |row| row.get(0))
        .map_err(|e| map_sqlite_error(db_path, e))?;
    if status != "ok" {
        return Err(RepoError::CorruptDatabase(format!(
            "PRAGMA quick_check(1) on '{}' returned '{status}'",
            db_path.display()
        )));
    }
    Ok(())
}

fn read_current_schema_version(conn: &Connection, db_path: &Path) -> Result<i64, RepoError> {
    let user_version: i64 = conn
        .query_row("PRAGMA user_version;", [], |row| row.get(0))
        .map_err(|e| map_sqlite_error(db_path, e))?;

    if user_version < 0 || user_version > CURRENT_SCHEMA_VERSION {
        return Err(RepoError::UnsupportedSchemaVersion {
            found: user_version,
            supported: CURRENT_SCHEMA_VERSION,
        });
    }

    let has_migrations_table: i64 = conn
        .query_row(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'",
            [],
            |row| row.get(0),
        )
        .map_err(|e| map_sqlite_error(db_path, e))?;

    if has_migrations_table == 0 {
        if user_version != 0 {
            return Err(RepoError::UnsupportedSchemaVersion {
                found: user_version,
                supported: CURRENT_SCHEMA_VERSION,
            });
        }
        return Ok(0);
    }

    let min_version: Option<i64> = conn
        .query_row("SELECT MIN(version) FROM schema_migrations", [], |row| {
            row.get(0)
        })
        .map_err(|e| map_sqlite_error(db_path, e))?;
    let max_version: Option<i64> = conn
        .query_row("SELECT MAX(version) FROM schema_migrations", [], |row| {
            row.get(0)
        })
        .map_err(|e| map_sqlite_error(db_path, e))?;

    if let Some(min_v) = min_version {
        if min_v < 1 {
            return Err(RepoError::UnsupportedSchemaVersion {
                found: min_v,
                supported: CURRENT_SCHEMA_VERSION,
            });
        }
    }

    match max_version {
        Some(max_v) => {
            if max_v > CURRENT_SCHEMA_VERSION {
                return Err(RepoError::UnsupportedSchemaVersion {
                    found: max_v,
                    supported: CURRENT_SCHEMA_VERSION,
                });
            }
            if max_v != user_version {
                return Err(RepoError::CorruptDatabase(format!(
                    "schema_migrations max version ({max_v}) does not match PRAGMA user_version ({user_version})"
                )));
            }
            Ok(max_v)
        }
        None => {
            if user_version != 0 {
                return Err(RepoError::CorruptDatabase(format!(
                    "schema_migrations is empty but PRAGMA user_version is {user_version}"
                )));
            }
            Ok(0)
        }
    }
}

fn migrate_and_seed(
    conn: &mut Connection,
    db_path: &Path,
    data_root: &Path,
    initial_version: i64,
) -> Result<(), RepoError> {
    for migration in MIGRATIONS {
        if migration.version <= initial_version {
            continue;
        }
        let tx = conn
            .transaction()
            .map_err(|e| map_sqlite_error(db_path, e))?;

        tx.execute_batch(migration.sql)
            .map_err(|e| map_sqlite_error(db_path, e))?;

        tx.execute(
            "INSERT INTO schema_migrations (version, name, applied_at)
             VALUES (?1, ?2, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![migration.version, migration.name],
        )
        .map_err(|e| map_sqlite_error(db_path, e))?;

        // Seed default bootstrap config strictly when initializing a brand-new database (v0 -> v1).
        if initial_version == 0 && migration.version == 1 {
            let defaults = BootstrapConfig::for_data_root(data_root);
            defaults.validate().map_err(RepoError::InvalidConfig)?;
            tx.execute(
                "INSERT INTO bootstrap_config (
                    id,
                    schema_version,
                    data_root_path,
                    preferred_locale,
                    preferred_calendar,
                    preferred_currency,
                    preferred_theme,
                    updated_at
                ) VALUES (1, ?1, ?2, ?3, ?4, ?5, ?6, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
                params![
                    i64::from(defaults.schema_version),
                    defaults.data_root_path,
                    defaults.preferred_locale,
                    defaults.preferred_calendar,
                    defaults.preferred_currency,
                    defaults.preferred_theme,
                ],
            )
            .map_err(|e| map_sqlite_error(db_path, e))?;
        }

        tx.pragma_update(None, "user_version", migration.version)
            .map_err(|e| map_sqlite_error(db_path, e))?;

        tx.commit().map_err(|e| map_sqlite_error(db_path, e))?;
    }

    Ok(())
}

fn map_sqlite_error(db_path: &Path, err: rusqlite::Error) -> RepoError {
    if matches!(
        err.sqlite_error_code(),
        Some(ErrorCode::NotADatabase) | Some(ErrorCode::DatabaseCorrupt)
    ) {
        return RepoError::CorruptDatabase(format!("'{}': {err}", db_path.display()));
    }
    RepoError::Storage(format!("SQLite error on '{}': {err}", db_path.display()))
}


fn validate_profile_category(category: &str) -> Result<(), RepoError> {
    if category != "machine" && category != "material" {
        return Err(RepoError::InvalidConfig("Profile category must be 'machine' or 'material'".into()));
    }
    Ok(())
}

fn validate_profile(profile: &super::PersistentProfile) -> Result<(), RepoError> {
    validate_profile_category(&profile.category)?;
    if profile.id.trim().is_empty() || profile.id.len() > 80 {
        return Err(RepoError::InvalidConfig("Profile id must contain 1 to 80 characters".into()));
    }
    if profile.name.trim().is_empty() || profile.name.len() > 120 {
        return Err(RepoError::InvalidConfig("Profile name must contain 1 to 120 characters".into()));
    }
    if !profile.payload.is_object() {
        return Err(RepoError::InvalidConfig("Profile payload must be a JSON object".into()));
    }
    let encoded = serde_json::to_vec(&profile.payload).map_err(|e| RepoError::InvalidConfig(format!("Invalid profile payload: {e}")))?;
    if encoded.len() > 256 * 1024 {
        return Err(RepoError::InvalidConfig("Profile payload exceeds 256 KiB".into()));
    }
    Ok(())
}
