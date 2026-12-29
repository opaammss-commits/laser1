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
    AppRepository, CustomerUpdate, MaterialUpdate, NewCustomer, NewInventoryMovement, NewMaterial, NewOrder, NewOrderItem, NewOrderItemMaterial, NewPayment, NewCashOutflow, UpdateOrder, RepoError, SqliteLocalRepository, CURRENT_SCHEMA_VERSION,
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
    let business_migration_count: i64 = raw
        .query_row("SELECT COUNT(*) FROM schema_migrations WHERE version = 3 AND name = 'business_domain_foundation'", [], |r| r.get(0))
        .expect("business migration query failed");
    assert_eq!(business_migration_count, 1);
}

#[test]
fn v1_database_migrates_without_reseeding_legacy_bootstrap_config() {
    let root = TempDataRoot::new("v1-to-current-migration");
    let initial = SqliteLocalRepository::open_in_data_root(root.path())
        .expect("initialize database");
    let db_path = initial.db_path().to_path_buf();
    initial.close().expect("close initial repository");

    // Rewind only the business schema to v1 while preserving a real legacy bootstrap row.
    // This simulates an existing installation upgrading from the pre-business schema.
    let raw = Connection::open(&db_path).expect("open database for legacy setup");
    raw.execute_batch(
        "DROP TABLE order_item_materials;
         DROP TABLE profiles;
         DROP TABLE payments;
         DROP TABLE inventory_movements;
         DROP TABLE order_items;
         DROP TABLE orders;
         DROP TABLE materials;
         DROP TABLE customers;
         DELETE FROM schema_migrations WHERE version > 1;
         UPDATE bootstrap_config
            SET data_root_path = 'legacy-data-root',
                preferred_theme = 'light'
          WHERE id = 1;
         PRAGMA user_version = 1;"
    ).expect("rewind business tables to v1");
    raw.close().expect("close legacy setup connection");

    let upgraded = SqliteLocalRepository::open_in_data_root(root.path())
        .expect("upgrade legacy v1 database");
    let config = upgraded.load_bootstrap_config().expect("load preserved config");
    assert_eq!(config.data_root_path, "legacy-data-root");
    assert_eq!(config.preferred_theme, "light");

    let check = Connection::open(upgraded.db_path()).expect("open upgraded database");
    let user_version: i64 = check
        .query_row("PRAGMA user_version", [], |row| row.get(0))
        .expect("read upgraded user_version");
    assert_eq!(user_version, CURRENT_SCHEMA_VERSION);

    let applied_migrations: i64 = check
        .query_row("SELECT COUNT(*) FROM schema_migrations WHERE version BETWEEN 1 AND 6", [], |row| row.get(0))
        .expect("count applied migrations");
    assert_eq!(applied_migrations, 6);

    let business_tables: i64 = check
        .query_row(
            "SELECT COUNT(*) FROM sqlite_master
             WHERE type = 'table'
               AND name IN ('customers', 'materials', 'orders', 'order_items',
                            'inventory_movements', 'payments', 'order_item_materials')",
            [],
            |row| row.get(0),
        )
        .expect("count migrated business tables");
    assert_eq!(business_tables, 7);

    check.close().expect("close migration assertions");
    upgraded.close().expect("close upgraded repository");
}

#[test]
fn upgrades_pr5_v4_database_without_losing_business_data_or_recreating_indexes() {
    let root = TempDataRoot::new("pr5-v4-compatibility");
    let initial = SqliteLocalRepository::open_in_data_root(root.path())
        .expect("initialize integration schema");
    let db_path = initial.db_path().to_path_buf();
    initial.close().expect("close initial repository");

    // Re-shape the current schema metadata to match PR #5's version layout:
    // v2 business domain, v3 order material requirements, v4 cash-outflow index.
    // Keep the actual business tables and a customer row to prove data is preserved.
    let raw = Connection::open(&db_path).expect("open database for PR #5 compatibility setup");
    raw.execute(
        "INSERT INTO customers (id, full_name, created_at, updated_at)
         VALUES ('legacy-customer', 'Legacy Customer', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
        [],
    ).expect("insert legacy customer");
    raw.execute_batch(
        "DROP TABLE profiles;
         DELETE FROM schema_migrations WHERE version > 1;
         INSERT INTO schema_migrations (version, name, applied_at)
             VALUES (2, 'business_domain_foundation', '2026-01-01T00:00:00Z');
         INSERT INTO schema_migrations (version, name, applied_at)
             VALUES (3, 'order_material_requirements', '2026-01-01T00:00:00Z');
         INSERT INTO schema_migrations (version, name, applied_at)
             VALUES (4, 'cash_outflow_category_index', '2026-01-01T00:00:00Z');
         PRAGMA user_version = 4;"
    ).expect("simulate PR #5 v4 migration history");
    raw.close().expect("close compatibility setup");

    let upgraded = SqliteLocalRepository::open_in_data_root(root.path())
        .expect("PR #5 v4 database must upgrade without duplicate-index failure");
    upgraded.close().expect("close upgraded repository");

    let check = Connection::open(&db_path).expect("reopen upgraded database");
    let user_version: i64 = check
        .query_row("PRAGMA user_version", [], |row| row.get(0))
        .expect("read upgraded schema version");
    assert_eq!(user_version, CURRENT_SCHEMA_VERSION);

    let preserved_customer: String = check
        .query_row(
            "SELECT full_name FROM customers WHERE id = 'legacy-customer'",
            [],
            |row| row.get(0),
        )
        .expect("legacy business data must remain");
    assert_eq!(preserved_customer, "Legacy Customer");

    let profiles_table: i64 = check
        .query_row(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'profiles'",
            [],
            |row| row.get(0),
        )
        .expect("check profiles table");
    assert_eq!(profiles_table, 1);

    let payment_index_count: i64 = check
        .query_row(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'index' AND name = 'payments_category_date_idx'",
            [],
            |row| row.get(0),
        )
        .expect("check payment category index");
    assert_eq!(payment_index_count, 1);

    let profile_migration_count: i64 = check
        .query_row(
            "SELECT COUNT(*) FROM schema_migrations WHERE version = 6 AND name = 'ensure_persistent_machine_material_profiles'",
            [],
            |row| row.get(0),
        )
        .expect("check compatibility migration record");
    assert_eq!(profile_migration_count, 1);
    check.close().expect("close compatibility assertions");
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
                supported: CURRENT_SCHEMA_VERSION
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
    for table in ["bootstrap_config", "schema_migrations", "profiles", "customers", "materials", "orders", "order_items", "inventory_movements", "payments", "order_item_materials"] {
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
fn business_schema_migrates_existing_database_and_enforces_financial_constraints() {
    let root = TempDataRoot::new("business-schema");
    let dirs = DataDirectories::from_root(root.path());
    dirs.ensure_exists().expect("create directories");
    let db_path = dirs.db_path();

    // Construct a real v1 database to verify an in-place upgrade, not just fresh initialization.
    {
        let legacy = Connection::open(&db_path).expect("create v1 database");
        legacy.execute_batch(
            "CREATE TABLE schema_migrations (
                version INTEGER PRIMARY KEY NOT NULL,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
             );
             INSERT INTO schema_migrations (version, name, applied_at)
             VALUES (1, 'initial_bootstrap_config', '2026-01-01T00:00:00Z');
             CREATE TABLE bootstrap_config (
                id INTEGER PRIMARY KEY NOT NULL CHECK (id = 1),
                schema_version INTEGER NOT NULL CHECK (schema_version = 1),
                data_root_path TEXT NOT NULL CHECK (length(trim(data_root_path)) > 0),
                preferred_locale TEXT NOT NULL CHECK (preferred_locale IN ('fa-IR')),
                preferred_calendar TEXT NOT NULL CHECK (preferred_calendar IN ('jalali', 'gregorian')),
                preferred_currency TEXT NOT NULL CHECK (preferred_currency IN ('IRT', 'IRR')),
                preferred_theme TEXT NOT NULL CHECK (preferred_theme IN ('dark', 'light')),
                updated_at TEXT NOT NULL
             );
             INSERT INTO bootstrap_config
                (id, schema_version, data_root_path, preferred_locale, preferred_calendar, preferred_currency, preferred_theme, updated_at)
             VALUES
                (1, 1, 'legacy-data-root', 'fa-IR', 'jalali', 'IRT', 'dark', '2026-01-01T00:00:00Z');
             PRAGMA user_version = 1;"
        ).expect("seed v1 schema");
        legacy.close().expect("close v1 database");
    }

    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("upgrade v1 database");
    let original_config = repo.load_bootstrap_config().expect("bootstrap config missing");
    assert_eq!(original_config.data_root_path, "legacy-data-root");
    let db_path = repo.db_path().to_path_buf();
    repo.close().expect("close failed");

    let conn = Connection::open(&db_path).expect("raw open failed");
    conn.pragma_update(None, "foreign_keys", 1i64).expect("enable foreign keys");
    let version: i64 = conn.query_row("PRAGMA user_version", [], |r| r.get(0)).unwrap();
    assert_eq!(version, CURRENT_SCHEMA_VERSION);

    // Existing v1 user settings survive the additive v2 migration unchanged.
    let saved_root: String = conn.query_row(
        "SELECT data_root_path FROM bootstrap_config WHERE id = 1", [], |r| r.get(0)
    ).unwrap();
    assert_eq!(saved_root, original_config.data_root_path);

    conn.execute(
        "INSERT INTO customers (id, full_name, phone, created_at, updated_at)
         VALUES ('c1', 'Customer One', '09120000001', '2026-01-01', '2026-01-01')", []
    ).unwrap();
    assert!(conn.execute(
        "INSERT INTO customers (id, full_name, phone, created_at, updated_at)
         VALUES ('c2', 'Duplicate Phone', '09120000001', '2026-01-01', '2026-01-01')", []
    ).is_err());

    conn.execute(
        "INSERT INTO materials (id, name, material_type, thickness_microns, stock_unit, created_at, updated_at)
         VALUES ('m1', 'MDF 3mm', 'mdf', 3000, 'sheet', '2026-01-01', '2026-01-01')", []
    ).unwrap();
    conn.execute(
        "INSERT INTO orders (id, order_number, customer_id, status, subtotal_rial, discount_rial, tax_rial, total_rial, created_at, updated_at)
         VALUES ('o1', 'LC-0001', 'c1', 'confirmed', 10000, 1000, 900, 9900, '2026-01-01', '2026-01-01')", []
    ).unwrap();
    conn.execute(
        "INSERT INTO order_items (id, order_id, description, quantity_milli, unit_price_rial, line_total_rial, material_cost_rial, created_at)
         VALUES ('i1', 'o1', 'Laser-cut MDF part', 1000, 10000, 10000, 2500, '2026-01-01')", []
    ).unwrap();
    conn.execute(
        "INSERT INTO order_item_materials
            (id, order_item_id, material_id, material_name_snapshot, stock_unit_snapshot,
             quantity_milli, unit_cost_rial, created_at)
         VALUES ('om1', 'i1', 'm1', 'MDF 3mm', 'sheet', 1000, 2500, '2026-01-01')", []
    ).unwrap();
    assert!(conn.execute(
        "INSERT INTO order_item_materials
            (id, order_item_id, material_id, material_name_snapshot, stock_unit_snapshot,
             quantity_milli, unit_cost_rial, created_at)
         VALUES ('om-bad', 'i1', 'm1', 'MDF 3mm', 'sheet', 0, 2500, '2026-01-01')", []
    ).is_err(), "required material quantity must be positive");
    conn.execute(
        "INSERT INTO inventory_movements (id, material_id, quantity_delta_milli, unit_cost_rial, movement_type, occurred_at)
         VALUES ('s1', 'm1', 2000, 2500, 'purchase', '2026-01-01')", []
    ).unwrap();
    conn.execute(
        "INSERT INTO payments (id, order_id, direction, amount_rial, payment_method, paid_at, created_at)
         VALUES ('p1', 'o1', 'in', 5000, 'card', '2026-01-01', '2026-01-01')", []
    ).unwrap();

    let paid: i64 = conn.query_row(
        "SELECT COALESCE(SUM(amount_rial), 0) FROM payments WHERE order_id = 'o1' AND direction = 'in'", [], |r| r.get(0)
    ).unwrap();
    assert_eq!(paid, 5000);
    let stock_milli: i64 = conn.query_row(
        "SELECT COALESCE(SUM(quantity_delta_milli), 0) FROM inventory_movements WHERE material_id = 'm1'", [], |r| r.get(0)
    ).unwrap();
    assert_eq!(stock_milli, 2000);

    assert!(conn.execute(
        "INSERT INTO payments (id, direction, amount_rial, payment_method, paid_at, created_at)
         VALUES ('bad-payment', 'in', -1, 'cash', '2026-01-01', '2026-01-01')", []
    ).is_err());
    assert!(conn.execute(
        "INSERT INTO orders (id, order_number, status, subtotal_rial, discount_rial, tax_rial, total_rial, created_at, updated_at)
         VALUES ('bad-order', 'LC-BAD', 'draft', 100, 20, 0, 99, '2026-01-01', '2026-01-01')", []
    ).is_err());

    conn.close().expect("raw close failed");
}

#[test]
fn customer_crud_is_persistent_searchable_and_soft_deleted() {
    let root = TempDataRoot::new("customer-crud");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open failed");

    let created = repo.create_customer(&NewCustomer {
        full_name: "  Ali Rezaei  ".to_string(),
        phone: Some("09120000001".to_string()),
        email: Some("ali@example.com".to_string()),
        notes: Some("  Workshop customer  ".to_string()),
    }).expect("create customer failed");
    assert_eq!(created.full_name, "Ali Rezaei");
    assert_eq!(created.notes.as_deref(), Some("Workshop customer"));

    assert_eq!(repo.list_customers(None).unwrap().len(), 1);
    assert_eq!(repo.list_customers(Some("0912")).unwrap().len(), 1);
    assert_eq!(repo.list_customers(Some("not-found")).unwrap().len(), 0);

    let duplicate = repo.create_customer(&NewCustomer {
        full_name: "Duplicate".to_string(),
        phone: Some("09120000001".to_string()),
        email: None,
        notes: None,
    });
    assert!(duplicate.is_err(), "active customer phone must be unique");

    let updated = repo.update_customer(&CustomerUpdate {
        id: created.id.clone(),
        full_name: "Ali Rezaei Updated".to_string(),
        phone: None,
        email: Some("new@example.com".to_string()),
        notes: None,
    }).expect("update customer failed");
    assert_eq!(updated.full_name, "Ali Rezaei Updated");
    assert_eq!(updated.phone, None);
    assert_eq!(updated.email.as_deref(), Some("new@example.com"));

    repo.archive_customer(&created.id).expect("archive customer failed");
    assert!(repo.list_customers(None).unwrap().is_empty());
    assert!(repo.update_customer(&CustomerUpdate {
        id: created.id.clone(),
        full_name: "Should not update".to_string(),
        phone: None,
        email: None,
        notes: None,
    }).is_err());

    repo.close().expect("close failed");
    let reopened = SqliteLocalRepository::open_in_data_root(root.path()).expect("reopen failed");
    assert!(reopened.list_customers(None).unwrap().is_empty());
    reopened.close().expect("reopened close failed");
}

#[test]
fn material_crud_and_inventory_ledger_preserve_stock_invariants() {
    let root = TempDataRoot::new("material-inventory");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open failed");

    let material = repo.create_material(&NewMaterial {
        name: "MDF 3mm".to_string(),
        material_type: "mdf".to_string(),
        thickness_microns: Some(3000),
        stock_unit: "sheet".to_string(),
        reorder_level_milli: 2000,
        default_unit_cost_rial: 850_000,
    }).expect("create material failed");
    assert_eq!(material.stock_quantity_milli, 0);
    assert_eq!(repo.list_materials(None).unwrap().len(), 1);
    assert_eq!(repo.list_materials(Some("MDF")).unwrap().len(), 1);

    let purchased = repo.record_inventory_movement(&NewInventoryMovement {
        material_id: material.id.clone(),
        quantity_delta_milli: 5000,
        unit_cost_rial: 800_000,
        movement_type: "purchase".to_string(),
        reference_type: Some("supplier_invoice".to_string()),
        reference_id: Some("INV-100".to_string()),
        note: Some("Initial stock".to_string()),
    }).expect("purchase movement failed");
    assert_eq!(purchased.stock_quantity_milli, 5000);

    let consumed = repo.record_inventory_movement(&NewInventoryMovement {
        material_id: material.id.clone(),
        quantity_delta_milli: -1500,
        unit_cost_rial: 800_000,
        movement_type: "consumption".to_string(),
        reference_type: Some("manual_job".to_string()),
        reference_id: None,
        note: None,
    }).expect("consumption movement failed");
    assert_eq!(consumed.stock_quantity_milli, 3500);

    assert!(repo.record_inventory_movement(&NewInventoryMovement {
        material_id: material.id.clone(),
        quantity_delta_milli: -4000,
        unit_cost_rial: 800_000,
        movement_type: "consumption".to_string(),
        reference_type: None,
        reference_id: None,
        note: None,
    }).is_err(), "stock must never become negative");

    assert!(repo.record_inventory_movement(&NewInventoryMovement {
        material_id: material.id.clone(),
        quantity_delta_milli: -100,
        unit_cost_rial: 800_000,
        movement_type: "purchase".to_string(),
        reference_type: None,
        reference_id: None,
        note: None,
    }).is_err(), "purchase must increase stock");

    assert!(repo.update_material(&MaterialUpdate {
        id: material.id.clone(),
        name: "MDF 3mm".to_string(),
        material_type: "mdf".to_string(),
        thickness_microns: Some(3000),
        stock_unit: "meter".to_string(),
        reorder_level_milli: 2000,
        default_unit_cost_rial: 850_000,
    }).is_err(), "stock unit must not change after movements");

    let updated = repo.update_material(&MaterialUpdate {
        id: material.id.clone(),
        name: "MDF Premium 3mm".to_string(),
        material_type: "mdf".to_string(),
        thickness_microns: Some(3000),
        stock_unit: "sheet".to_string(),
        reorder_level_milli: 3000,
        default_unit_cost_rial: 900_000,
    }).expect("update material failed");
    assert_eq!(updated.name, "MDF Premium 3mm");
    assert_eq!(updated.stock_quantity_milli, 3500);

    repo.archive_material(&material.id).expect("archive material failed");
    assert!(repo.list_materials(None).unwrap().is_empty());
    assert!(repo.record_inventory_movement(&NewInventoryMovement {
        material_id: material.id.clone(),
        quantity_delta_milli: 1000,
        unit_cost_rial: 900_000,
        movement_type: "purchase".to_string(),
        reference_type: None,
        reference_id: None,
        note: None,
    }).is_err(), "archived material must reject new movements");

    repo.close().expect("close failed");
    let reopened = SqliteLocalRepository::open_in_data_root(root.path()).expect("reopen failed");
    assert!(reopened.list_materials(None).unwrap().is_empty());
    reopened.close().expect("reopened close failed");
}


#[test]
fn orders_status_and_partial_payments_are_transactional_and_persistent() {
    let root = TempDataRoot::new("orders-payments");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open repository");
    let customer = repo.create_customer(&NewCustomer {
        full_name: "Order Customer".to_string(),
        phone: Some("09121112233".to_string()),
        email: None,
        notes: None,
    }).expect("create customer");

    let material = repo.create_material(&NewMaterial {
        name: "MDF 3mm".to_string(), material_type: "mdf".to_string(),
        thickness_microns: Some(3000), stock_unit: "sheet".to_string(),
        reorder_level_milli: 0, default_unit_cost_rial: 800_000,
    }).expect("create material");
    repo.record_inventory_movement(&NewInventoryMovement {
        material_id: material.id.clone(), quantity_delta_milli: 3000,
        unit_cost_rial: 800_000, movement_type: "purchase".to_string(),
        reference_type: None, reference_id: None, note: None,
    }).expect("stock material");
    let order = repo.create_order(&NewOrder {
        customer_id: Some(customer.id.clone()),
        items: vec![NewOrderItem {
            description: "MDF laser cut".to_string(),
            quantity_milli: 1500,
            unit_price_rial: 2000,
            materials: vec![NewOrderItemMaterial { material_id: material.id.clone(), quantity_milli: 1200 }],
        }],
        discount_rial: 500,
        tax_rial: 100,
        notes: Some("Test order".to_string()),
    }).expect("create order");
    assert!(order.order_number.starts_with("LC-"));
    assert_eq!(order.subtotal_rial, 3000);
    assert_eq!(order.total_rial, 2600);
    assert_eq!(order.balance_rial, 2600);
    assert_eq!(order.items.len(), 1);
    assert_eq!(order.items[0].material_cost_rial, 960_000, "material cost must come from the persisted material snapshot");
    assert_eq!(repo.list_orders(Some(&order.order_number)).unwrap().len(), 1);

    let confirmed = repo.update_order_status(&order.id, "confirmed").expect("confirm");
    assert_eq!(confirmed.status, "confirmed");
    assert!(repo.update_order_status(&order.id, "completed").is_err(),
        "must not skip the in-progress state");

    let in_progress = repo.update_order_status(&order.id, "in_progress").expect("start production");
    assert_eq!(in_progress.status, "in_progress");
    let completed = repo.update_order_status(&order.id, "completed").expect("complete and consume stock");
    assert_eq!(completed.status, "completed");
    assert_eq!(repo.list_materials(None).unwrap()[0].stock_quantity_milli, 1800);

    let stock_limited = repo.create_order(&NewOrder {
        customer_id: Some(customer.id.clone()),
        items: vec![NewOrderItem {
            description: "Second MDF job".to_string(),
            quantity_milli: 1000,
            unit_price_rial: 1000,
            materials: vec![NewOrderItemMaterial {
                material_id: material.id.clone(), quantity_milli: 2000,
            }],
        }],
        discount_rial: 0, tax_rial: 0, notes: None,
    }).expect("create second order");
    repo.update_order_status(&stock_limited.id, "confirmed").expect("confirm second order");
    repo.update_order_status(&stock_limited.id, "in_progress").expect("start second order");
    assert!(repo.update_order_status(&stock_limited.id, "completed").is_err(),
        "insufficient stock must reject completion");
    let still_open = repo.list_orders(Some(&stock_limited.order_number)).unwrap().remove(0);
    assert_eq!(still_open.status, "in_progress", "failed completion must roll back status");
    assert_eq!(repo.list_materials(None).unwrap()[0].stock_quantity_milli, 1800,
        "failed completion must not append a partial inventory movement");

    let partial = repo.record_order_payment(&NewPayment {
        order_id: order.id.clone(),
        amount_rial: 1000,
        payment_method: "card".to_string(),
        reference: Some("TRACE-1".to_string()),
        note: None,
        paid_at: None,
    }).expect("record partial payment");
    assert_eq!(partial.paid_rial, 1000);
    assert_eq!(partial.balance_rial, 1600);
    assert_eq!(repo.list_order_payments(&order.id).unwrap().len(), 1);

    let summary = repo.get_financial_summary().expect("load financial summary");
    assert_eq!(summary.completed_orders_count, 1);
    assert_eq!(summary.completed_revenue_rial, 2600);
    assert_eq!(summary.material_cost_rial, 960_000);
    assert_eq!(summary.gross_profit_rial, -957_400);
    assert_eq!(summary.customer_receipts_rial, 1000);
    assert_eq!(summary.cash_outflows_rial, 0);
    assert_eq!(summary.operating_expenses_rial, 0);
    assert_eq!(summary.net_profit_rial, -957_400);
    assert_eq!(summary.outstanding_order_balance_rial, 2600);

    assert!(repo.record_order_payment(&NewPayment {
        order_id: order.id.clone(),
        amount_rial: 1601,
        payment_method: "cash".to_string(),
        reference: None,
        note: None,
        paid_at: None,
    }).is_err(), "overpayment must be rejected");

    repo.close().expect("close repository");
    let reopened = SqliteLocalRepository::open_in_data_root(root.path()).expect("reopen repository");
    let persisted = reopened.list_orders(None).expect("list persisted orders");
    assert_eq!(persisted.len(), 2, "both the completed order and stock-limited order must persist");
    let persisted_paid_order = persisted.iter()
        .find(|candidate| candidate.id == order.id)
        .expect("original paid order must persist");
    assert_eq!(persisted_paid_order.paid_rial, 1000);
    assert_eq!(persisted_paid_order.balance_rial, 1600);
    assert_eq!(persisted_paid_order.items[0].description, "MDF laser cut");
    reopened.close().expect("close reopened repository");
}


#[test]
fn cash_outflows_are_categorized_persistent_and_separated_from_material_purchases() {
    let root = TempDataRoot::new("cash-outflows");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open repository");

    let rent = repo.record_cash_outflow(&NewCashOutflow {
        amount_rial: 1_250_000,
        payment_method: "transfer".to_string(),
        category: "rent".to_string(),
        reference: Some("RENT-2026-12".to_string()),
        note: Some("Workshop rent".to_string()),
        paid_at: Some("2026-12-01T10:00:00Z".to_string()),
    }).expect("record rent");
    assert_eq!(rent.direction, "out");
    assert_eq!(rent.order_id, None);
    assert_eq!(rent.category.as_deref(), Some("rent"));

    repo.record_cash_outflow(&NewCashOutflow {
        amount_rial: 3_000_000,
        payment_method: "card".to_string(),
        category: "material_purchase".to_string(),
        reference: None,
        note: Some("MDF stock purchase".to_string()),
        paid_at: None,
    }).expect("record material purchase");

    // Legacy rows may contain a blank category. Keep them visible in cash flow,
    // but do not silently classify them as operating expenses.
    let db_path = repo.db_path().to_path_buf();
    let legacy = Connection::open(&db_path).expect("open database for legacy fixture");
    legacy.execute(
        "INSERT INTO payments (id, order_id, direction, amount_rial, payment_method, category, paid_at, created_at)
         VALUES ('legacy-unclassified-outflow', NULL, 'out', 500_000, 'cash', '   ', '2026-12-02T10:00:00Z', '2026-12-02T10:00:00Z')",
        [],
    ).expect("insert legacy unclassified outflow");
    legacy.close().expect("close legacy fixture connection");

    assert_eq!(repo.list_cash_outflows().unwrap().len(), 3);
    assert!(repo.record_cash_outflow(&NewCashOutflow {
        amount_rial: 100,
        payment_method: "cash".to_string(),
        category: "  ".to_string(),
        reference: None,
        note: None,
        paid_at: None,
    }).is_err(), "category must not be empty");

    let summary = repo.get_financial_summary().expect("load summary");
    assert_eq!(summary.cash_outflows_rial, 4_750_000);
    assert_eq!(summary.operating_expenses_rial, 1_250_000);
    assert_eq!(summary.net_profit_rial, -1_250_000);

    repo.close().expect("close repository");
    let reopened = SqliteLocalRepository::open_in_data_root(root.path()).expect("reopen repository");
    let outflows = reopened.list_cash_outflows().expect("list persisted outflows");
    assert_eq!(outflows.len(), 3);
    assert!(outflows.iter().any(|entry| entry.category.as_deref() == Some("material_purchase")));
    reopened.close().expect("close reopened repository");
}


#[test]
fn draft_order_updates_are_atomic_validated_and_persistent() {
    let root = TempDataRoot::new("order-update");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open repository");
    let customer = repo.create_customer(&NewCustomer {
        full_name: "Editable Customer".to_string(),
        phone: None, email: None, notes: None,
    }).expect("create customer");
    let material = repo.create_material(&NewMaterial {
        name: "MDF 3mm".to_string(),
        material_type: "mdf".to_string(),
        thickness_microns: Some(3000),
        stock_unit: "sheet".to_string(),
        reorder_level_milli: 1000,
        default_unit_cost_rial: 800_000,
    }).expect("create material");

    let order = repo.create_order(&NewOrder {
        customer_id: Some(customer.id.clone()),
        items: vec![NewOrderItem {
            description: "Initial item".to_string(),
            quantity_milli: 1000,
            unit_price_rial: 100_000,
            materials: vec![],
        }],
        discount_rial: 0, tax_rial: 0, notes: Some("before".to_string()),
    }).expect("create order");

    let updated = repo.update_order(&UpdateOrder {
        id: order.id.clone(),
        customer_id: Some(customer.id.clone()),
        items: vec![
            NewOrderItem { description: "Updated item".to_string(), quantity_milli: 2000,
                unit_price_rial: 125_000, materials: vec![NewOrderItemMaterial {
                    material_id: material.id.clone(), quantity_milli: 1500,
                }] },
            NewOrderItem { description: "Second line".to_string(), quantity_milli: 1000,
                unit_price_rial: 50_000, materials: vec![] },
        ],
        discount_rial: 25_000, tax_rial: 5_000, notes: Some("after".to_string()),
    }).expect("update draft order");
    assert_eq!(updated.id, order.id);
    assert_eq!(updated.order_number, order.order_number, "editing must preserve the generated order number");
    assert_eq!(updated.subtotal_rial, 300_000);
    assert_eq!(updated.total_rial, 280_000);
    assert_eq!(updated.items.len(), 2);
    assert_eq!(updated.items[0].description, "Updated item");
    assert_eq!(updated.items[0].material_cost_rial, 1_200_000);
    assert_eq!(updated.items[0].materials.len(), 1);
    assert_eq!(updated.items[0].materials[0].material_name, "MDF 3mm");
    assert_eq!(updated.items[0].materials[0].quantity_milli, 1500);
    assert_eq!(updated.notes.as_deref(), Some("after"));

    repo.update_material(&MaterialUpdate {
        id: material.id.clone(),
        name: "MDF 3mm - new price".to_string(),
        material_type: "mdf".to_string(),
        thickness_microns: Some(3000),
        stock_unit: "sheet".to_string(),
        reorder_level_milli: 1000,
        default_unit_cost_rial: 950_000,
    }).expect("update material price");
    let snapshot_after_price_change = repo.list_orders(None).expect("reload order").remove(0);
    assert_eq!(snapshot_after_price_change.items[0].material_cost_rial, 1_200_000,
        "saved order cost must not change when current material price changes");
    assert_eq!(snapshot_after_price_change.items[0].materials[0].unit_cost_rial, 800_000);

    let invalid = repo.update_order(&UpdateOrder {
        id: order.id.clone(), customer_id: None,
        items: vec![NewOrderItem { description: "Bad".to_string(), quantity_milli: 0,
            unit_price_rial: 1, materials: vec![] }],
        discount_rial: 0, tax_rial: 0, notes: None,
    });
    assert!(invalid.is_err(), "invalid edits must be rejected");

    repo.update_order_status(&order.id, "confirmed").expect("confirm order");
    assert!(repo.update_order(&UpdateOrder {
        id: order.id.clone(), customer_id: None,
        items: vec![NewOrderItem { description: "Late edit".to_string(), quantity_milli: 1000,
            unit_price_rial: 1, materials: vec![] }],
        discount_rial: 0, tax_rial: 0, notes: None,
    }).is_err(), "confirmed orders must not be editable");

    repo.record_inventory_movement(&NewInventoryMovement {
        material_id: material.id.clone(),
        quantity_delta_milli: 2000,
        unit_cost_rial: 950_000,
        movement_type: "purchase".to_string(),
        reference_type: None,
        reference_id: None,
        note: Some("Stock for edited order".to_string()),
    }).expect("add stock for edited order");
    repo.update_order_status(&order.id, "in_progress").expect("start edited order");
    repo.update_order_status(&order.id, "completed").expect("complete edited order");
    let consumed_material = repo.list_materials(None).expect("list consumed material").remove(0);
    assert_eq!(consumed_material.stock_quantity_milli, 500,
        "completion must consume the material quantity attached during draft edit");

    repo.close().expect("close repository");
    let reopened = SqliteLocalRepository::open_in_data_root(root.path()).expect("reopen repository");
    let persisted = reopened.list_orders(None).expect("list persisted orders").remove(0);
    assert_eq!(persisted.total_rial, 280_000);
    assert_eq!(persisted.items.len(), 2);
    assert_eq!(persisted.items[0].description, "Updated item");
    assert_eq!(persisted.items[0].material_cost_rial, 1_200_000);
    assert_eq!(persisted.items[0].materials[0].material_id, material.id);
    reopened.close().expect("close reopened repository");
}


#[test]
fn accepted_orders_keep_customer_and_material_snapshots_after_archiving() {
    let root = TempDataRoot::new("archived-order-snapshots");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open repository");
    let customer = repo.create_customer(&NewCustomer {
        full_name: "Snapshot Customer".to_string(),
        phone: None,
        email: None,
        notes: None,
    }).expect("create customer");
    let material = repo.create_material(&NewMaterial {
        name: "MDF Snapshot 3mm".to_string(),
        material_type: "mdf".to_string(),
        thickness_microns: Some(3000),
        stock_unit: "sheet".to_string(),
        reorder_level_milli: 0,
        default_unit_cost_rial: 10_000,
    }).expect("create material");
    repo.record_inventory_movement(&NewInventoryMovement {
        material_id: material.id.clone(),
        quantity_delta_milli: 5_000,
        unit_cost_rial: 10_000,
        movement_type: "purchase".to_string(),
        reference_type: None,
        reference_id: None,
        note: None,
    }).expect("stock material");

    let order = repo.create_order(&NewOrder {
        customer_id: Some(customer.id.clone()),
        items: vec![
            NewOrderItem {
                description: "First line".to_string(),
                quantity_milli: 1_000,
                unit_price_rial: 50_000,
                materials: vec![NewOrderItemMaterial {
                    material_id: material.id.clone(),
                    quantity_milli: 1_000,
                }],
            },
            NewOrderItem {
                description: "Second line".to_string(),
                quantity_milli: 1_000,
                unit_price_rial: 75_000,
                materials: vec![NewOrderItemMaterial {
                    material_id: material.id.clone(),
                    quantity_milli: 1_500,
                }],
            },
        ],
        discount_rial: 0,
        tax_rial: 0,
        notes: None,
    }).expect("create accepted order");

    repo.archive_customer(&customer.id).expect("archive customer");
    repo.archive_material(&material.id).expect("archive material");
    assert!(repo.list_customers(None).unwrap().is_empty());
    assert!(repo.list_materials(None).unwrap().is_empty());

    let archived_order = repo.list_orders(Some(&order.order_number)).unwrap().remove(0);
    assert_eq!(archived_order.customer_name.as_deref(), Some("Snapshot Customer"));
    assert_eq!(archived_order.items[0].materials[0].material_name, "MDF Snapshot 3mm");
    assert_eq!(archived_order.items[1].materials[0].material_name, "MDF Snapshot 3mm");

    repo.update_order_status(&order.id, "confirmed").expect("confirm order");
    repo.update_order_status(&order.id, "in_progress").expect("start order");
    let completed = repo.update_order_status(&order.id, "completed")
        .expect("an accepted order must remain completable after material archival");
    assert_eq!(completed.status, "completed");

    let db = Connection::open(repo.db_path()).expect("open database for ledger assertion");
    let remaining: i64 = db.query_row(
        "SELECT COALESCE(SUM(quantity_delta_milli), 0)
         FROM inventory_movements WHERE material_id = ?1",
        [&material.id],
        |row| row.get(0),
    ).expect("read remaining stock");
    assert_eq!(remaining, 2_500,
        "multiple order lines using the same material must aggregate into one 2,500 milli-unit consumption");
    let consumption_count: i64 = db.query_row(
        "SELECT COUNT(*) FROM inventory_movements
         WHERE material_id = ?1 AND reference_type = 'order' AND reference_id = ?2",
        rusqlite::params![material.id, order.id],
        |row| row.get(0),
    ).expect("count order consumption movements");
    assert_eq!(consumption_count, 1, "shared material requirements must be aggregated");

    db.close().expect("close assertion connection");
    repo.close().expect("close repository");
    let reopened = SqliteLocalRepository::open_in_data_root(root.path()).expect("reopen repository");
    let persisted = reopened.list_orders(Some(&order.order_number)).unwrap().remove(0);
    assert_eq!(persisted.status, "completed");
    assert_eq!(persisted.customer_name.as_deref(), Some("Snapshot Customer"));
    assert_eq!(persisted.items[1].materials[0].quantity_milli, 1_500);
    reopened.close().expect("close reopened repository");
}


#[test]
fn paid_order_cancellation_is_blocked_and_cash_outflows_stay_unlinked() {
    let root = TempDataRoot::new("payment-cancellation-boundary");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open repository");

    let paid_order = repo.create_order(&NewOrder {
        customer_id: None,
        items: vec![NewOrderItem {
            description: "Partially paid job".to_string(),
            quantity_milli: 1_000,
            unit_price_rial: 100_000,
            materials: vec![],
        }],
        discount_rial: 0,
        tax_rial: 0,
        notes: None,
    }).expect("create paid order");
    repo.record_order_payment(&NewPayment {
        order_id: paid_order.id.clone(),
        amount_rial: 25_000,
        payment_method: "card".to_string(),
        reference: None,
        note: None,
        paid_at: None,
    }).expect("record partial payment");

    assert!(repo.update_order_status(&paid_order.id, "cancelled").is_err(),
        "an order with incoming payments must not be cancelled without refund handling");
    let still_draft = repo.list_orders(Some(&paid_order.order_number)).unwrap().remove(0);
    assert_eq!(still_draft.status, "draft");
    assert_eq!(still_draft.paid_rial, 25_000);
    assert_eq!(still_draft.balance_rial, 75_000);

    let unpaid_order = repo.create_order(&NewOrder {
        customer_id: None,
        items: vec![NewOrderItem {
            description: "Unpaid job".to_string(),
            quantity_milli: 1_000,
            unit_price_rial: 50_000,
            materials: vec![],
        }],
        discount_rial: 0,
        tax_rial: 0,
        notes: None,
    }).expect("create unpaid order");
    let cancelled = repo.update_order_status(&unpaid_order.id, "cancelled")
        .expect("unpaid order may be cancelled");
    assert_eq!(cancelled.status, "cancelled");

    repo.record_cash_outflow(&NewCashOutflow {
        amount_rial: 10_000,
        payment_method: "cash".to_string(),
        category: "rent".to_string(),
        reference: None,
        note: None,
        paid_at: None,
    }).expect("record independent cash outflow");

    assert_eq!(repo.list_order_payments(&paid_order.id).unwrap().len(), 1);
    assert!(repo.list_order_payments(&unpaid_order.id).unwrap().is_empty());
    assert_eq!(repo.list_cash_outflows().unwrap().len(), 1);
    let summary = repo.get_financial_summary().expect("load financial summary");
    assert_eq!(summary.customer_receipts_rial, 25_000);
    assert_eq!(summary.cash_outflows_rial, 10_000);
    assert_eq!(summary.operating_expenses_rial, 10_000);
    assert_eq!(summary.outstanding_order_balance_rial, 75_000,
        "cash outflows and cancelled orders must not alter customer order balances");

    repo.close().expect("close repository");
    let reopened = SqliteLocalRepository::open_in_data_root(root.path()).expect("reopen repository");
    assert_eq!(reopened.list_order_payments(&paid_order.id).unwrap().len(), 1);
    assert_eq!(reopened.list_cash_outflows().unwrap().len(), 1);
    reopened.close().expect("close reopened repository");
}

#[test]
fn material_stock_unit_cannot_change_after_order_material_snapshot() {
    let root = TempDataRoot::new("material-unit-order-snapshot");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open repository");
    let material = repo.create_material(&NewMaterial {
        name: "MDF 3mm".to_string(),
        material_type: "mdf".to_string(),
        thickness_microns: Some(3000),
        stock_unit: "sheet".to_string(),
        reorder_level_milli: 0,
        default_unit_cost_rial: 800_000,
    }).expect("create material");

    let order = repo.create_order(&NewOrder {
        customer_id: None,
        items: vec![NewOrderItem {
            description: "Test product".to_string(),
            quantity_milli: 1000,
            unit_price_rial: 1_000_000,
            materials: vec![NewOrderItemMaterial {
                material_id: material.id.clone(),
                quantity_milli: 500,
            }],
        }],
        discount_rial: 0,
        tax_rial: 0,
        notes: None,
    }).expect("create order with material snapshot");
    assert_eq!(order.items[0].materials[0].stock_unit, "sheet");

    assert!(
        repo.update_material(&MaterialUpdate {
            id: material.id.clone(),
            name: "MDF 3mm".to_string(),
            material_type: "mdf".to_string(),
            thickness_microns: Some(3000),
            stock_unit: "meter".to_string(),
            reorder_level_milli: 0,
            default_unit_cost_rial: 800_000,
        }).is_err(),
        "stock unit must remain stable after an order captures its material unit"
    );

    let unchanged = repo.list_materials(None).expect("list materials");
    assert_eq!(unchanged[0].stock_unit, "sheet");
    repo.close().expect("close repository");
}


#[test]
fn create_material_with_opening_stock_commits_material_and_ledger_together() {
    let root = TempDataRoot::new("atomic-opening-stock-success");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open repository");
    let created = repo.create_material_with_opening_stock(
        &NewMaterial {
            name: "MDF 3mm".to_string(),
            material_type: "mdf".to_string(),
            thickness_microns: Some(3000),
            stock_unit: "sheet".to_string(),
            reorder_level_milli: 1000,
            default_unit_cost_rial: 850_000,
        },
        2500,
        Some("Opening stock"),
    ).expect("atomic material creation should succeed");

    assert_eq!(created.stock_quantity_milli, 2500);
    let conn = Connection::open(repo.db_path()).expect("open verification connection");
    let movement_count: i64 = conn.query_row(
        "SELECT COUNT(*) FROM inventory_movements WHERE material_id = ?1",
        [&created.id],
        |row| row.get(0),
    ).expect("count opening movement");
    assert_eq!(movement_count, 1);
    let movement: (i64, i64, String) = conn.query_row(
        "SELECT quantity_delta_milli, unit_cost_rial, movement_type
         FROM inventory_movements WHERE material_id = ?1",
        [&created.id],
        |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?)),
    ).expect("read opening movement");
    assert_eq!(movement, (2500, 850_000, "purchase".to_string()));
    conn.close().expect("close verification connection");
    repo.close().expect("close repository");
}

#[test]
fn failed_opening_stock_insert_rolls_back_material_creation() {
    let root = TempDataRoot::new("atomic-opening-stock-rollback");
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open repository");
    let db_path = repo.db_path().to_path_buf();
    let conn = Connection::open(&db_path).expect("open trigger connection");
    conn.execute_batch(
        "CREATE TRIGGER reject_opening_stock
         BEFORE INSERT ON inventory_movements
         BEGIN
             SELECT RAISE(ABORT, 'forced opening stock failure');
         END;"
    ).expect("install failure trigger");
    conn.close().expect("close trigger connection");

    let result = repo.create_material_with_opening_stock(
        &NewMaterial {
            name: "Plywood 3mm".to_string(),
            material_type: "plywood".to_string(),
            thickness_microns: Some(3000),
            stock_unit: "sheet".to_string(),
            reorder_level_milli: 0,
            default_unit_cost_rial: 700_000,
        },
        1000,
        Some("Must roll back"),
    );
    assert!(result.is_err(), "trigger should reject the opening movement");
    assert!(
        repo.list_materials(None).expect("list materials").is_empty(),
        "material row must roll back when its opening movement fails"
    );
    repo.close().expect("close repository");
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
