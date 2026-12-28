//! Persistent SQLite repository integration tests.
//!
//! Covers:
//! - Database and DataDirectories initialization under `<DataRoot>/db/lasercalc.sqlite3`
//! - Default BootstrapConfig creation on first launch
//! - Saving modified configuration and persisting across explicit close + reopen
//! - Multiple read/write cycles without corruption
//! - Non-destructive rejection of unsupported future schema versions
//! - Detection of mismatched schema_migrations vs PRAGMA user_version
//! - Non-destructive rejection of corrupt/non-SQLite files (bytes preserved untouched)
//! - Validation rejection without overwriting existing valid configuration
//! - Explicit error when bootstrap_config row is missing from an existing v1 database
//! - Persistent resolve_data_root() never falling back to temp_dir()
//! - Zero floating-point columns in the SQLite schema

use lasercalc_desktop::config::{
    resolve_data_root, BootstrapConfig, DataDirectories, BOOTSTRAP_SCHEMA_VERSION, DB_FILENAME,
};
use lasercalc_desktop::repository::{
    AppRepository, RepoError, SqliteLocalRepository, CURRENT_SCHEMA_VERSION,
};
use rusqlite::Connection;
use std::fs;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

static TEST_COUNTER: AtomicU64 = AtomicU64::new(0);

struct TempDataRoot(PathBuf);

impl TempDataRoot {
    fn new(label: &str) -> Self {
        let seq = TEST_COUNTER.fetch_add(1, Ordering::Relaxed);
        let pid = std::process::id();
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos();
        let path = std::env::temp_dir().join(format!("lasercalc-sqlite-test-{label}-{pid}-{nanos}-{seq}"));
        fs::create_dir_all(&path).expect("failed to create temp test root");
        Self(path)
    }

    fn path(&self) -> &PathBuf {
        &self.0
    }
}

impl Drop for TempDataRoot {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

#[test]
fn initializes_new_database_under_db_directory_and_persists_defaults() {
    let root = TempDataRoot::new("init");
    let repo = SqliteLocalRepository::open_in_data_root(root.path())
        .expect("failed to initialize new SQLite repository");

    let expected_dirs = DataDirectories::from_root(root.path());
    assert!(expected_dirs.db_dir.is_dir());
    assert!(expected_dirs.vault_dir.is_dir());
    assert!(expected_dirs.backups_dir.is_dir());
    assert!(expected_dirs.exports_dir.is_dir());
    assert!(expected_dirs.logs_dir.is_dir());
    assert!(expected_dirs.cache_dir.is_dir());
    assert_eq!(repo.db_path(), expected_dirs.db_dir.join(DB_FILENAME));
    assert!(repo.db_path().is_file());

    let cfg = repo
        .load_bootstrap_config()
        .expect("failed to load seeded bootstrap config");
    assert_eq!(cfg.schema_version, BOOTSTRAP_SCHEMA_VERSION);
    assert_eq!(cfg.data_root_path, root.path().to_string_lossy().to_string());
    assert_eq!(cfg.preferred_locale, "fa-IR");
    assert_eq!(cfg.preferred_calendar, "jalali");
    assert_eq!(cfg.preferred_currency, "IRT");
    assert_eq!(cfg.preferred_theme, "dark");

    let db_path = repo.db_path().to_path_buf();
    repo.close().expect("clean close failed");

    let raw = Connection::open(&db_path).expect("raw open failed");
    let user_ver: i64 = raw
        .query_row("PRAGMA user_version;", [], |r| r.get(0))
        .expect("PRAGMA user_version failed");
    assert_eq!(user_ver, CURRENT_SCHEMA_VERSION);

    let migration_count: i64 = raw
        .query_row("SELECT COUNT(*) FROM schema_migrations WHERE version = 1", [], |r| r.get(0))
        .expect("schema_migrations query failed");
    assert_eq!(migration_count, 1);
}

#[test]
fn saves_modified_config_and_survives_close_and_reopen() {
    let root = TempDataRoot::new("persist");

    let repo1 = SqliteLocalRepository::open_in_data_root(root.path()).expect("open 1 failed");
    let updated = BootstrapConfig {
        schema_version: BOOTSTRAP_SCHEMA_VERSION,
        data_root_path: root.path().to_string_lossy().to_string(),
        preferred_locale: "fa-IR".to_string(),
        preferred_calendar: "gregorian".to_string(),
        preferred_currency: "IRR".to_string(),
        preferred_theme: "light".to_string(),
    };
    repo1
        .save_bootstrap_config(&updated)
        .expect("save modified config failed");
    repo1.close().expect("close 1 failed");

    // Closed repository must fail explicitly instead of silently reopening or returning defaults.
    assert!(matches!(repo1.load_bootstrap_config(), Err(RepoError::Closed)));
    assert!(matches!(
        repo1.save_bootstrap_config(&updated),
        Err(RepoError::Closed)
    ));
    drop(repo1);

    // Reopen a brand-new repository instance on the exact same database file.
    let repo2 = SqliteLocalRepository::open_in_data_root(root.path()).expect("open 2 failed");
    let reloaded = repo2
        .load_bootstrap_config()
        .expect("reload after reopen failed");
    assert_eq!(reloaded, updated);
    repo2.close().expect("close 2 failed");

    // Reopen a third time to prove existing values are never overwritten by defaults.
    let repo3 = SqliteLocalRepository::open_in_data_root(root.path()).expect("open 3 failed");
    assert_eq!(repo3.load_bootstrap_config().unwrap(), updated);
    repo3.close().expect("close 3 failed");
}

#[test]
fn handles_multiple_sequential_reads_and_writes_without_corruption() {
    let root = TempDataRoot::new("cycles");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open failed");

    let mut last = repo.load_bootstrap_config().expect("initial load failed");
    for i in 0..50u32 {
        last.preferred_calendar = if i % 2 == 0 { "jalali" } else { "gregorian" }.to_string();
        last.preferred_currency = if i % 3 == 0 { "IRT" } else { "IRR" }.to_string();
        last.preferred_theme = if i % 5 == 0 { "dark" } else { "light" }.to_string();
        repo.save_bootstrap_config(&last)
            .expect("save during cycle failed");
        let check = repo
            .load_bootstrap_config()
            .expect("load during cycle failed");
        assert_eq!(check, last);
    }

    let db_path = repo.db_path().to_path_buf();
    repo.close().expect("close failed");

    let reopened = SqliteLocalRepository::open_in_data_root(root.path()).expect("reopen failed");
    assert_eq!(reopened.load_bootstrap_config().unwrap(), last);
    reopened.close().expect("reopen close failed");

    let raw = Connection::open(&db_path).expect("raw open failed");
    let quick: String = raw
        .query_row("PRAGMA quick_check(1);", [], |r| r.get(0))
        .expect("quick_check failed");
    assert_eq!(quick, "ok");
}

#[test]
fn rejects_unsupported_future_schema_version_without_modifying_file() {
    let root = TempDataRoot::new("future-schema");
    let dirs = DataDirectories::from_root(root.path());
    dirs.ensure_exists().expect("create dirs failed");
    let db_path = dirs.db_path();

    {
        let conn = Connection::open(&db_path).expect("raw create failed");
        conn.execute_batch(
            "CREATE TABLE sentinel (val TEXT NOT NULL);
             INSERT INTO sentinel (val) VALUES ('keep-me');
             PRAGMA user_version = 99;",
        )
        .expect("seed future db failed");
        conn.close().expect("raw close failed");
    }
    let bytes_before = fs::read(&db_path).expect("read bytes before failed");

    let err = SqliteLocalRepository::open_in_data_root(root.path())
        .err()
        .expect("future schema version must be rejected");
    assert!(
        matches!(
            err,
            RepoError::UnsupportedSchemaVersion {
                found: 99,
                supported: 2
            }
        ),
        "unexpected error: {err:?}"
    );

    let bytes_after = fs::read(&db_path).expect("read bytes after failed");
    assert_eq!(
        bytes_before, bytes_after,
        "unsupported database file must not be modified"
    );

    let raw = Connection::open(&db_path).expect("raw reopen failed");
    let val: String = raw
        .query_row("SELECT val FROM sentinel", [], |r| r.get(0))
        .expect("sentinel query failed");
    assert_eq!(val, "keep-me");
}

#[test]
fn rejects_mismatched_schema_migrations_and_user_version() {
    let root = TempDataRoot::new("mismatch");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("init failed");
    let db_path = repo.db_path().to_path_buf();
    repo.close().expect("close failed");

    {
        let conn = Connection::open(&db_path).expect("raw open failed");
        conn.pragma_update(None, "user_version", 0i64)
            .expect("alter user_version failed");
        conn.close().expect("raw close failed");
    }

    let err = SqliteLocalRepository::open_in_data_root(root.path())
        .err()
        .expect("mismatched version metadata must fail");
    assert!(
        matches!(err, RepoError::CorruptDatabase(_)),
        "expected CorruptDatabase, got {err:?}"
    );
}

#[test]
fn rejects_corrupt_non_sqlite_file_without_overwriting_it() {
    let root = TempDataRoot::new("corrupt");
    let dirs = DataDirectories::from_root(root.path());
    dirs.ensure_exists().expect("create dirs failed");
    let db_path = dirs.db_path();

    let sentinel = b"CORRUPT-USER-DATA-DO-NOT-DELETE";
    fs::write(&db_path, sentinel).expect("write corrupt sentinel failed");

    let err = SqliteLocalRepository::open_in_data_root(root.path())
        .err()
        .expect("corrupt file must fail explicitly");
    assert!(
        matches!(err, RepoError::CorruptDatabase(_)),
        "expected CorruptDatabase, got {err:?}"
    );

    let preserved = fs::read(&db_path).expect("read corrupt file failed");
    assert_eq!(preserved.as_slice(), sentinel);
}

#[test]
fn rejects_invalid_config_values_without_overwriting_existing_row() {
    let root = TempDataRoot::new("invalid-cfg");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open failed");
    let original = repo.load_bootstrap_config().expect("load failed");

    let mut bad_currency = original.clone();
    bad_currency.preferred_currency = "USD".to_string();
    assert!(matches!(
        repo.save_bootstrap_config(&bad_currency),
        Err(RepoError::InvalidConfig(_))
    ));

    let mut bad_theme = original.clone();
    bad_theme.preferred_theme = "neon".to_string();
    assert!(matches!(
        repo.save_bootstrap_config(&bad_theme),
        Err(RepoError::InvalidConfig(_))
    ));

    let mut bad_version = original.clone();
    bad_version.schema_version = 2;
    assert!(matches!(
        repo.save_bootstrap_config(&bad_version),
        Err(RepoError::InvalidConfig(_))
    ));

    let mut empty_root = original.clone();
    empty_root.data_root_path = "".to_string();
    assert!(matches!(
        repo.save_bootstrap_config(&empty_root),
        Err(RepoError::InvalidConfig(_))
    ));

    assert_eq!(repo.load_bootstrap_config().unwrap(), original);
    repo.close().expect("close failed");
}

#[test]
fn fails_explicitly_when_bootstrap_row_is_missing_on_existing_v1_db() {
    let root = TempDataRoot::new("missing-row");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open failed");
    let db_path = repo.db_path().to_path_buf();
    repo.close().expect("close failed");

    {
        let conn = Connection::open(&db_path).expect("raw open failed");
        conn.execute("DELETE FROM bootstrap_config WHERE id = 1", [])
            .expect("delete failed");
        conn.close().expect("raw close failed");
    }

    let reopened = SqliteLocalRepository::open_in_data_root(root.path()).expect("reopen failed");
    assert!(matches!(
        reopened.load_bootstrap_config(),
        Err(RepoError::MissingConfig)
    ));
    reopened.close().expect("close failed");
}

#[test]
fn resolve_data_root_returns_persistent_path_and_never_uses_temp_dir() {
    let resolved = resolve_data_root().expect("persistent DataRoot should resolve in CI/desktop env");
    assert!(resolved.is_absolute(), "DataRoot must be absolute: {}", resolved.display());
    assert!(
        !resolved.starts_with(std::env::temp_dir()),
        "DataRoot must not live inside temp_dir: {} (temp={})",
        resolved.display(),
        std::env::temp_dir().display()
    );
}

#[test]
fn schema_contains_no_floating_point_columns() {
    let root = TempDataRoot::new("no-floats");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open failed");
    let db_path = repo.db_path().to_path_buf();
    repo.close().expect("close failed");

    let conn = Connection::open(&db_path).expect("raw open failed");
    for table in ["bootstrap_config", "schema_migrations", "profiles"] {
        let pragma = format!("PRAGMA table_info({table});");
        let mut stmt = conn.prepare(&pragma).expect("prepare table_info failed");
        let types: Vec<String> = stmt
            .query_map([], |row| row.get::<_, String>(2))
            .expect("query_map failed")
            .map(|r| r.expect("row read failed").to_uppercase())
            .collect();
        assert!(!types.is_empty(), "table {table} must have columns");
        for col_type in types {
            assert!(
                !col_type.contains("REAL")
                    && !col_type.contains("FLOAT")
                    && !col_type.contains("DOUBLE"),
                "floating-point column type '{col_type}' found in table {table}"
            );
        }
    }
}


#[test]
fn machine_and_material_profiles_are_isolated_defaulted_and_persistent() {
    use lasercalc_desktop::repository::PersistentProfile;
    let root = TempDataRoot::new("profiles");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open failed");

    let machine_a = PersistentProfile {
        id: "machine-co2-main".into(),
        category: "machine".into(),
        name: "CO2 Workshop".into(),
        payload: serde_json::json!({
            "work_area_width_mm": 900,
            "work_area_height_mm": 600,
            "controller": "Ruida",
            "cut_speed_mm_s": 22.5,
            "acceleration_mm_s2": 1000,
            "calibration_factor": 1.0
        }),
        is_default: true,
    };
    let machine_b = PersistentProfile {
        id: "machine-co2-backup".into(),
        category: "machine".into(),
        name: "Backup CO2".into(),
        payload: serde_json::json!({"work_area_width_mm": 600, "work_area_height_mm": 400}),
        is_default: true,
    };
    let material = PersistentProfile {
        id: "material-mdf-3".into(),
        category: "material".into(),
        name: "MDF 3 mm".into(),
        payload: serde_json::json!({
            "material_code": "mdf",
            "thickness_mm": 3,
            "operations": {"cut": {"speed_mm_s": 22, "power_percent": 53, "pass_count": 1}}
        }),
        is_default: true,
    };

    repo.save_profile(&machine_a).expect("save machine A");
    repo.save_profile(&machine_b).expect("save machine B");
    repo.save_profile(&material).expect("save material");
    let machines = repo.list_profiles("machine").expect("list machines");
    assert_eq!(machines.len(), 2);
    assert!(!machines.iter().find(|p| p.id == machine_a.id).unwrap().is_default);
    assert!(machines.iter().find(|p| p.id == machine_b.id).unwrap().is_default);
    let materials = repo.list_profiles("material").expect("list materials");
    assert_eq!(materials.len(), 1);
    assert!(materials[0].is_default);

    let db_path = repo.db_path().to_path_buf();
    repo.close().expect("close failed");
    let reopened = SqliteLocalRepository::open_at_path(&db_path, root.path()).expect("reopen failed");
    assert_eq!(reopened.list_profiles("machine").unwrap().len(), 2);
    assert_eq!(reopened.list_profiles("material").unwrap()[0].payload["thickness_mm"], 3);
    reopened.delete_profile("material", "material-mdf-3").expect("delete material");
    assert!(reopened.list_profiles("material").unwrap().is_empty());
    reopened.close().expect("close reopened");
}

#[test]
fn rejects_invalid_profile_category_payload_and_missing_ids() {
    use lasercalc_desktop::repository::PersistentProfile;
    let root = TempDataRoot::new("invalid-profile");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open failed");
    let bad_category = PersistentProfile {
        id: "x".into(), category: "device".into(), name: "Bad".into(),
        payload: serde_json::json!({}), is_default: false,
    };
    assert!(matches!(repo.save_profile(&bad_category), Err(RepoError::InvalidConfig(_))));
    let bad_payload = PersistentProfile {
        id: "x".into(), category: "machine".into(), name: "Bad".into(),
        payload: serde_json::json!([]), is_default: false,
    };
    assert!(matches!(repo.save_profile(&bad_payload), Err(RepoError::InvalidConfig(_))));
    assert!(matches!(repo.delete_profile("machine", "missing"), Err(RepoError::InvalidConfig(_))));
    assert!(matches!(repo.list_profiles("device"), Err(RepoError::InvalidConfig(_))));
    repo.close().expect("close failed");
}



#[test]
fn profile_ids_cannot_be_reassigned_across_categories() {
    use lasercalc_desktop::repository::PersistentProfile;

    let root = TempDataRoot::new("profile-category-immutability");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open failed");
    let machine = PersistentProfile {
        id: "shared-profile-id".into(),
        category: "machine".into(),
        name: "Primary machine".into(),
        payload: serde_json::json!({"work_area_width_mm": 900}),
        is_default: true,
    };
    repo.save_profile(&machine).expect("save machine");

    let attempted_move = PersistentProfile {
        id: machine.id.clone(),
        category: "material".into(),
        name: "MDF 3 mm".into(),
        payload: serde_json::json!({"thickness_mm": 3}),
        is_default: true,
    };
    assert!(matches!(
        repo.save_profile(&attempted_move),
        Err(RepoError::InvalidConfig(message))
            if message.contains("different category")
    ));

    let machines = repo.list_profiles("machine").expect("list machines");
    assert_eq!(machines.len(), 1);
    assert_eq!(machines[0].name, "Primary machine");
    assert!(machines[0].is_default);
    assert!(repo.list_profiles("material").expect("list materials").is_empty());
    repo.close().expect("close failed");
}

#[test]
fn upgrades_existing_v1_database_to_v2_without_losing_bootstrap_settings() {
    let root = TempDataRoot::new("v1-to-v2");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("initial open failed");
    let mut expected = repo.load_bootstrap_config().expect("load config");
    expected.preferred_calendar = "gregorian".into();
    expected.preferred_currency = "IRR".into();
    expected.preferred_theme = "light".into();
    repo.save_bootstrap_config(&expected).expect("save custom config");
    let db_path = repo.db_path().to_path_buf();
    repo.close().expect("close failed");

    // Reconstruct a valid v1 state from the freshly initialized database.
    {
        let raw = Connection::open(&db_path).expect("raw open failed");
        raw.execute_batch(
            "DROP TABLE profiles;
             DROP INDEX IF EXISTS idx_profiles_category_name;
             DROP INDEX IF EXISTS idx_profiles_one_default_per_category;
             DELETE FROM schema_migrations WHERE version = 2;
             PRAGMA user_version = 1;",
        ).expect("reconstruct v1 schema failed");
        raw.close().expect("raw close failed");
    }

    let upgraded = SqliteLocalRepository::open_in_data_root(root.path()).expect("v1 migration failed");
    assert_eq!(upgraded.load_bootstrap_config().expect("load after migration"), expected);
    let db_path = upgraded.db_path().to_path_buf();
    upgraded.close().expect("close upgraded failed");
    let raw = Connection::open(db_path).expect("raw reopen failed");
    let version: i64 = raw.query_row("PRAGMA user_version", [], |row| row.get(0)).unwrap();
    assert_eq!(version, 2);
    let migration_name: String = raw.query_row(
        "SELECT name FROM schema_migrations WHERE version = 2", [], |row| row.get(0)
    ).unwrap();
    assert_eq!(migration_name, "persistent_machine_material_profiles");
}
