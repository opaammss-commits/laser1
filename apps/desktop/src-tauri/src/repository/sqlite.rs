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

use super::{AppRepository, Customer, CustomerUpdate, Material, MaterialUpdate, NewCustomer, NewInventoryMovement, NewMaterial, NewOrder, UpdateOrder, Order, OrderItem, NewPayment, NewRefund, NewCashOutflow, NewCashInflow, NewOrderCost, OrderCost, Payment, FinancialSummary, Product, NewProduct, ProductUpdate, RepoError};
use crate::config::{resolve_data_root, BootstrapConfig, DataDirectories};
use rusqlite::{params, Connection, ErrorCode, OptionalExtension};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::Duration;

pub const CURRENT_SCHEMA_VERSION: i64 = 7;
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
}, Migration {
    version: 3,
    name: "business_domain_foundation",
    sql: "
        CREATE TABLE customers (
            id              TEXT PRIMARY KEY NOT NULL,
            full_name       TEXT NOT NULL CHECK (length(trim(full_name)) > 0),
            phone           TEXT,
            email           TEXT,
            notes           TEXT,
            created_at      TEXT NOT NULL,
            updated_at      TEXT NOT NULL,
            archived_at     TEXT
        );

        CREATE UNIQUE INDEX customers_active_phone_unique
            ON customers(phone) WHERE phone IS NOT NULL AND archived_at IS NULL;
        CREATE INDEX customers_name_active_idx
            ON customers(full_name) WHERE archived_at IS NULL;

        CREATE TABLE materials (
            id                  TEXT PRIMARY KEY NOT NULL,
            name                TEXT NOT NULL CHECK (length(trim(name)) > 0),
            material_type       TEXT NOT NULL,
            thickness_microns   INTEGER CHECK (thickness_microns IS NULL OR thickness_microns > 0),
            stock_unit          TEXT NOT NULL CHECK (stock_unit IN ('sheet', 'meter', 'piece')),
            reorder_level_milli INTEGER NOT NULL DEFAULT 0 CHECK (reorder_level_milli >= 0),
            default_unit_cost_rial INTEGER NOT NULL DEFAULT 0 CHECK (default_unit_cost_rial >= 0),
            is_active           INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            created_at          TEXT NOT NULL,
            updated_at          TEXT NOT NULL
        );
        CREATE INDEX materials_active_name_idx ON materials(name) WHERE is_active = 1;

        CREATE TABLE orders (
            id                  TEXT PRIMARY KEY NOT NULL,
            order_number        TEXT NOT NULL UNIQUE,
            customer_id         TEXT REFERENCES customers(id) ON DELETE RESTRICT,
            status              TEXT NOT NULL CHECK (status IN ('draft', 'confirmed', 'in_progress', 'completed', 'cancelled')),
            subtotal_rial       INTEGER NOT NULL DEFAULT 0 CHECK (subtotal_rial >= 0),
            discount_rial       INTEGER NOT NULL DEFAULT 0 CHECK (discount_rial >= 0),
            tax_rial            INTEGER NOT NULL DEFAULT 0 CHECK (tax_rial >= 0),
            total_rial          INTEGER NOT NULL DEFAULT 0 CHECK (total_rial >= 0),
            notes               TEXT,
            created_at          TEXT NOT NULL,
            updated_at          TEXT NOT NULL,
            completed_at        TEXT,
            CHECK (discount_rial <= subtotal_rial),
            CHECK (total_rial = subtotal_rial - discount_rial + tax_rial)
        );
        CREATE INDEX orders_customer_created_idx ON orders(customer_id, created_at DESC);
        CREATE INDEX orders_status_created_idx ON orders(status, created_at DESC);

        CREATE TABLE order_items (
            id                      TEXT PRIMARY KEY NOT NULL,
            order_id                TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            description             TEXT NOT NULL CHECK (length(trim(description)) > 0),
            quantity_milli          INTEGER NOT NULL CHECK (quantity_milli > 0),
            unit_price_rial         INTEGER NOT NULL CHECK (unit_price_rial >= 0),
            line_total_rial         INTEGER NOT NULL CHECK (line_total_rial >= 0),
            material_cost_rial      INTEGER NOT NULL DEFAULT 0 CHECK (material_cost_rial >= 0),
            created_at              TEXT NOT NULL
        );
        CREATE INDEX order_items_order_idx ON order_items(order_id);

        CREATE TABLE inventory_movements (
            id                  TEXT PRIMARY KEY NOT NULL,
            material_id         TEXT NOT NULL REFERENCES materials(id) ON DELETE RESTRICT,
            quantity_delta_milli INTEGER NOT NULL CHECK (quantity_delta_milli <> 0),
            unit_cost_rial      INTEGER NOT NULL DEFAULT 0 CHECK (unit_cost_rial >= 0),
            movement_type       TEXT NOT NULL CHECK (movement_type IN ('purchase', 'consumption', 'adjustment', 'return')),
            reference_type      TEXT,
            reference_id        TEXT,
            note                TEXT,
            occurred_at         TEXT NOT NULL
        );
        CREATE INDEX inventory_material_date_idx
            ON inventory_movements(material_id, occurred_at DESC);

        CREATE TABLE payments (
            id                  TEXT PRIMARY KEY NOT NULL,
            order_id            TEXT REFERENCES orders(id) ON DELETE RESTRICT,
            direction           TEXT NOT NULL CHECK (direction IN ('in', 'out')),
            amount_rial         INTEGER NOT NULL CHECK (amount_rial > 0),
            payment_method      TEXT NOT NULL CHECK (payment_method IN ('cash', 'card', 'transfer', 'other')),
            category            TEXT,
            reference           TEXT,
            note                TEXT,
            paid_at             TEXT NOT NULL,
            created_at          TEXT NOT NULL
        );
        CREATE INDEX payments_order_date_idx ON payments(order_id, paid_at DESC);
        CREATE INDEX payments_direction_date_idx ON payments(direction, paid_at DESC);

    "
}, Migration {
    version: 4,
    name: "order_material_requirements",
    sql: "
        CREATE TABLE order_item_materials (
            id                      TEXT PRIMARY KEY NOT NULL,
            order_item_id           TEXT NOT NULL REFERENCES order_items(id) ON DELETE CASCADE,
            material_id             TEXT NOT NULL REFERENCES materials(id) ON DELETE RESTRICT,
            material_name_snapshot  TEXT NOT NULL CHECK (length(trim(material_name_snapshot)) > 0),
            stock_unit_snapshot     TEXT NOT NULL CHECK (stock_unit_snapshot IN ('sheet', 'meter', 'piece')),
            quantity_milli          INTEGER NOT NULL CHECK (quantity_milli > 0),
            unit_cost_rial           INTEGER NOT NULL CHECK (unit_cost_rial >= 0),
            created_at              TEXT NOT NULL,
            UNIQUE(order_item_id, material_id)
        );
        CREATE INDEX order_item_materials_material_idx
            ON order_item_materials(material_id);
    "
}, Migration {
    version: 5,
    name: "cash_outflow_category_index",
    sql: "
        CREATE INDEX payments_category_date_idx
            ON payments(category, paid_at DESC) WHERE direction = 'out';
    "
}, Migration {
    version: 6,
    name: "persistent_product_catalog",
    sql: "
        CREATE TABLE products (
            id                      TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
            sku                     TEXT UNIQUE,
            name                    TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 200),
            description             TEXT,
            specifications_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(specifications_json) AND json_type(specifications_json) = 'object'),
            material_id             TEXT REFERENCES materials(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
            material_quantity_milli INTEGER CHECK (material_quantity_milli IS NULL OR material_quantity_milli >= 0),
            base_price_rial         INTEGER CHECK (base_price_rial IS NULL OR base_price_rial >= 0),
            created_at              TEXT NOT NULL,
            updated_at              TEXT NOT NULL,
            archived_at             TEXT,
            CHECK (sku IS NULL OR length(trim(sku)) BETWEEN 1 AND 80)
        );
        CREATE INDEX products_active_name_idx ON products(name COLLATE NOCASE) WHERE archived_at IS NULL;
        CREATE INDEX products_material_idx ON products(material_id);
    "
}, Migration {
    version: 7,
    name: "order_cost_ledger",
    sql: "
        CREATE TABLE order_cost_items (
            id TEXT PRIMARY KEY NOT NULL,
            order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE RESTRICT,
            cost_type TEXT NOT NULL CHECK (cost_type IN ('cutting', 'engraving', 'labor', 'overhead', 'other')),
            description TEXT NOT NULL CHECK (length(trim(description)) BETWEEN 1 AND 300),
            amount_rial INTEGER NOT NULL CHECK (amount_rial >= 0),
            created_at TEXT NOT NULL
        );
        CREATE INDEX order_cost_order_idx ON order_cost_items(order_id, created_at DESC);
    "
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

    fn list_customers(&self, search: Option<&str>) -> Result<Vec<Customer>, RepoError> {
        let guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let term = search.map(str::trim).filter(|value| !value.is_empty());
        let mut stmt = conn.prepare(
            "SELECT id, full_name, phone, email, notes, created_at, updated_at
             FROM customers
             WHERE archived_at IS NULL
               AND (?1 IS NULL OR full_name LIKE '%' || ?1 || '%' OR phone LIKE '%' || ?1 || '%')
             ORDER BY full_name COLLATE NOCASE, created_at DESC"
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let rows = stmt.query_map([term], customer_from_row)
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        rows.collect::<Result<Vec<_>, _>>()
            .map_err(|e| map_sqlite_error(&self.db_path, e))
    }

    fn create_customer(&self, customer: &NewCustomer) -> Result<Customer, RepoError> {
        let full_name = customer.full_name.trim();
        validate_customer(full_name, customer.email.as_deref())?;
        let phone = clean_optional(customer.phone.as_deref());
        let email = clean_optional(customer.email.as_deref());
        let notes = clean_optional(customer.notes.as_deref());
        let id = uuid::Uuid::now_v7().to_string();

        let mut guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.execute(
            "INSERT INTO customers (id, full_name, phone, email, notes, created_at, updated_at)
             VALUES (?1, ?2, ?3, ?4, ?5, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                     strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![id, full_name, phone, email, notes],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let created = tx.query_row(
            "SELECT id, full_name, phone, email, notes, created_at, updated_at FROM customers WHERE id = ?1",
            [&id], customer_from_row
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(created)
    }

    fn update_customer(&self, customer: &CustomerUpdate) -> Result<Customer, RepoError> {
        let full_name = customer.full_name.trim();
        validate_customer(full_name, customer.email.as_deref())?;
        let phone = clean_optional(customer.phone.as_deref());
        let email = clean_optional(customer.email.as_deref());
        let notes = clean_optional(customer.notes.as_deref());

        let mut guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let changed = tx.execute(
            "UPDATE customers SET full_name = ?2, phone = ?3, email = ?4, notes = ?5,
             updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
             WHERE id = ?1 AND archived_at IS NULL",
            params![customer.id, full_name, phone, email, notes],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if changed != 1 {
            return Err(RepoError::Storage("Customer not found or already archived".to_string()));
        }
        let updated = tx.query_row(
            "SELECT id, full_name, phone, email, notes, created_at, updated_at FROM customers WHERE id = ?1",
            [&customer.id], customer_from_row
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(updated)
    }

    fn archive_customer(&self, id: &str) -> Result<(), RepoError> {
        let guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let changed = conn.execute(
            "UPDATE customers SET archived_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
             updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
             WHERE id = ?1 AND archived_at IS NULL",
            [id],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if changed != 1 {
            return Err(RepoError::Storage("Customer not found or already archived".to_string()));
        }
        Ok(())
    }

    fn list_materials(&self, search: Option<&str>) -> Result<Vec<Material>, RepoError> {
        let guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let term = search.map(str::trim).filter(|value| !value.is_empty());
        let mut stmt = conn.prepare(
            "SELECT m.id, m.name, m.material_type, m.thickness_microns, m.stock_unit,
                    m.reorder_level_milli, m.default_unit_cost_rial,
                    COALESCE((SELECT SUM(im.quantity_delta_milli)
                              FROM inventory_movements im WHERE im.material_id = m.id), 0),
                    m.created_at, m.updated_at
             FROM materials m
             WHERE m.is_active = 1
               AND (?1 IS NULL OR m.name LIKE '%' || ?1 || '%' OR m.material_type LIKE '%' || ?1 || '%')
             ORDER BY m.name COLLATE NOCASE"
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let rows = stmt.query_map([term], material_from_row)
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        rows.collect::<Result<Vec<_>, _>>()
            .map_err(|e| map_sqlite_error(&self.db_path, e))
    }

    fn create_material(&self, material: &NewMaterial) -> Result<Material, RepoError> {
        validate_material(&material.name, &material.material_type, material.thickness_microns,
            &material.stock_unit, material.reorder_level_milli, material.default_unit_cost_rial)?;
        let id = uuid::Uuid::now_v7().to_string();
        let name = material.name.trim();
        let material_type = material.material_type.trim();
        let mut guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.execute(
            "INSERT INTO materials (id, name, material_type, thickness_microns, stock_unit,
                reorder_level_milli, default_unit_cost_rial, created_at, updated_at)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7,
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![id, name, material_type, material.thickness_microns, material.stock_unit,
                material.reorder_level_milli, material.default_unit_cost_rial],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let created = query_material(&tx, &id).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(created)
    }

    fn create_material_with_opening_stock(
        &self,
        material: &NewMaterial,
        opening_stock_milli: i64,
        note: Option<&str>,
    ) -> Result<Material, RepoError> {
        validate_material(
            &material.name,
            &material.material_type,
            material.thickness_microns,
            &material.stock_unit,
            material.reorder_level_milli,
            material.default_unit_cost_rial,
        )?;
        if opening_stock_milli < 0 {
            return Err(RepoError::Storage("Opening stock cannot be negative".to_string()));
        }

        let material_id = uuid::Uuid::now_v7().to_string();
        let mut guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;

        tx.execute(
            "INSERT INTO materials (id, name, material_type, thickness_microns, stock_unit,
                reorder_level_milli, default_unit_cost_rial, created_at, updated_at)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7,
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![
                material_id,
                material.name.trim(),
                material.material_type.trim(),
                material.thickness_microns,
                material.stock_unit,
                material.reorder_level_milli,
                material.default_unit_cost_rial
            ],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;

        if opening_stock_milli > 0 {
            tx.execute(
                "INSERT INTO inventory_movements (id, material_id, quantity_delta_milli, unit_cost_rial,
                    movement_type, reference_type, reference_id, note, occurred_at)
                 VALUES (?1, ?2, ?3, ?4, 'purchase', 'opening_stock', NULL, ?5,
                    strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
                params![
                    uuid::Uuid::now_v7().to_string(),
                    material_id,
                    opening_stock_milli,
                    material.default_unit_cost_rial,
                    clean_optional(note),
                ],
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        }

        let created = query_material(&tx, &material_id)
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(created)
    }

    fn update_material(&self, material: &MaterialUpdate) -> Result<Material, RepoError> {
        validate_material(&material.name, &material.material_type, material.thickness_microns,
            &material.stock_unit, material.reorder_level_milli, material.default_unit_cost_rial)?;
        let mut guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let existing_unit: Option<String> = tx.query_row(
            "SELECT stock_unit FROM materials WHERE id = ?1 AND is_active = 1",
            [&material.id], |row| row.get(0)
        ).optional().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let existing_unit = existing_unit.ok_or_else(|| RepoError::Storage("Material not found or inactive".to_string()))?;
        if existing_unit != material.stock_unit {
            let has_history: bool = tx.query_row(
                "SELECT EXISTS(SELECT 1 FROM inventory_movements WHERE material_id = ?1)
                    OR EXISTS(SELECT 1 FROM order_item_materials WHERE material_id = ?1)",
                [&material.id], |row| row.get(0)
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            if has_history {
                return Err(RepoError::Storage(
                    "Stock unit cannot change after inventory or order material history exists".to_string()
                ));
            }
        }
        tx.execute(
            "UPDATE materials SET name = ?2, material_type = ?3, thickness_microns = ?4,
                stock_unit = ?5, reorder_level_milli = ?6, default_unit_cost_rial = ?7,
                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
             WHERE id = ?1 AND is_active = 1",
            params![material.id, material.name.trim(), material.material_type.trim(),
                material.thickness_microns, material.stock_unit, material.reorder_level_milli,
                material.default_unit_cost_rial],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let updated = query_material(&tx, &material.id)
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(updated)
    }

    fn archive_material(&self, id: &str) -> Result<(), RepoError> {
        let guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let changed = conn.execute(
            "UPDATE materials SET is_active = 0,
                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
             WHERE id = ?1 AND is_active = 1",
            [id],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if changed != 1 {
            return Err(RepoError::Storage("Material not found or already inactive".to_string()));
        }
        Ok(())
    }

    fn record_inventory_movement(&self, movement: &NewInventoryMovement) -> Result<Material, RepoError> {
        validate_movement(movement)?;
        let id = uuid::Uuid::now_v7().to_string();
        let mut guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let active: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM materials WHERE id = ?1 AND is_active = 1)",
            [&movement.material_id], |row| row.get(0)
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if !active {
            return Err(RepoError::Storage("Material not found or inactive".to_string()));
        }
        let current: i64 = tx.query_row(
            "SELECT COALESCE(SUM(quantity_delta_milli), 0)
             FROM inventory_movements WHERE material_id = ?1",
            [&movement.material_id], |row| row.get(0)
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let next = current.checked_add(movement.quantity_delta_milli)
            .ok_or_else(|| RepoError::Storage("Inventory quantity overflow".to_string()))?;
        if next < 0 {
            return Err(RepoError::Storage("Inventory movement would make stock negative".to_string()));
        }
        tx.execute(
            "INSERT INTO inventory_movements (id, material_id, quantity_delta_milli, unit_cost_rial,
                movement_type, reference_type, reference_id, note, occurred_at)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8,
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![id, movement.material_id, movement.quantity_delta_milli, movement.unit_cost_rial,
                movement.movement_type, clean_optional(movement.reference_type.as_deref()),
                clean_optional(movement.reference_id.as_deref()), clean_optional(movement.note.as_deref())],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let updated = query_material(&tx, &movement.material_id)
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(updated)
    }


    fn list_orders(&self, search: Option<&str>) -> Result<Vec<Order>, RepoError> {
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let term = search.map(str::trim).filter(|v| !v.is_empty());
        let mut stmt = conn.prepare(
            "SELECT o.id FROM orders o LEFT JOIN customers c ON c.id = o.customer_id
             WHERE (?1 IS NULL OR o.order_number LIKE '%' || ?1 || '%'
                    OR COALESCE(c.full_name, '') LIKE '%' || ?1 || '%')
             ORDER BY o.created_at DESC, o.order_number DESC"
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let ids = stmt.query_map([term], |row| row.get::<_, String>(0))
            .map_err(|e| map_sqlite_error(&self.db_path, e))?
            .collect::<Result<Vec<_>, _>>().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        ids.iter().map(|id| query_order(conn, id).map_err(|e| map_sqlite_error(&self.db_path, e))).collect()
    }

    fn create_order(&self, order: &NewOrder) -> Result<Order, RepoError> {
        if order.items.is_empty() || order.items.len() > 200 {
            return Err(RepoError::Storage("An order must contain between 1 and 200 items".to_string()));
        }
        if order.discount_rial < 0 || order.tax_rial < 0 {
            return Err(RepoError::Storage("Discount and tax must not be negative".to_string()));
        }
        let mut subtotal: i64 = 0;
        for item in &order.items {
            if item.description.trim().is_empty() || item.description.chars().count() > 240
                || item.quantity_milli <= 0 || item.unit_price_rial < 0 {
                return Err(RepoError::Storage("Order item fields are invalid".to_string()));
            }
            let product = i128::from(item.quantity_milli)
                .checked_mul(i128::from(item.unit_price_rial))
                .ok_or_else(|| RepoError::Storage("Order line total overflow".to_string()))?;
            let line = i64::try_from((product + 500) / 1000)
                .map_err(|_| RepoError::Storage("Order line total exceeds supported Rial range".to_string()))?;
            subtotal = subtotal.checked_add(line)
                .ok_or_else(|| RepoError::Storage("Order subtotal overflow".to_string()))?;
        }
        if order.discount_rial > subtotal {
            return Err(RepoError::Storage("Discount cannot exceed order subtotal".to_string()));
        }
        let total = subtotal.checked_sub(order.discount_rial)
            .and_then(|v| v.checked_add(order.tax_rial))
            .ok_or_else(|| RepoError::Storage("Order total overflow".to_string()))?;
        let id = uuid::Uuid::now_v7().to_string();
        let mut guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if let Some(customer_id) = order.customer_id.as_deref().map(str::trim).filter(|v| !v.is_empty()) {
            let active: bool = tx.query_row(
                "SELECT EXISTS(SELECT 1 FROM customers WHERE id = ?1 AND archived_at IS NULL)",
                [customer_id], |row| row.get(0)
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            if !active { return Err(RepoError::Storage("Customer not found or archived".to_string())); }
        }
        let day: String = tx.query_row("SELECT strftime('%Y%m%d', 'now')", [], |row| row.get(0))
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let prefix = format!("LC-{day}-");
        let sequence: i64 = tx.query_row(
            "SELECT COALESCE(MAX(CAST(substr(order_number, length(?1) + 1) AS INTEGER)), 0) + 1
             FROM orders WHERE order_number LIKE ?1 || '%'",
            [&prefix], |row| row.get(0)
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let order_number = format!("{prefix}{sequence:04}");
        tx.execute(
            "INSERT INTO orders (id, order_number, customer_id, status, subtotal_rial, discount_rial,
                tax_rial, total_rial, notes, created_at, updated_at)
             VALUES (?1, ?2, ?3, 'draft', ?4, ?5, ?6, ?7, ?8,
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![id, order_number, order.customer_id.as_deref().map(str::trim).filter(|v| !v.is_empty()),
                subtotal, order.discount_rial, order.tax_rial, total, clean_optional(order.notes.as_deref())]
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        for item in &order.items {
            let line = i64::try_from((i128::from(item.quantity_milli) * i128::from(item.unit_price_rial) + 500) / 1000)
                .map_err(|_| RepoError::Storage("Order line total exceeds supported Rial range".to_string()))?;
            let item_id = uuid::Uuid::now_v7().to_string();
            tx.execute(
                "INSERT INTO order_items (id, order_id, description, quantity_milli, unit_price_rial,
                    line_total_rial, material_cost_rial, created_at)
                 VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
                params![item_id, id, item.description.trim(),
                    item.quantity_milli, item.unit_price_rial, line, 0i64]
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            let mut material_cost_rial = 0i64;
            for requirement in &item.materials {
                if requirement.quantity_milli <= 0 {
                    return Err(RepoError::Storage("Required material quantity must be greater than zero".to_string()));
                }
                let snapshot: Option<(String, String, i64)> = tx.query_row(
                    "SELECT name, stock_unit, default_unit_cost_rial FROM materials
                     WHERE id = ?1 AND is_active = 1",
                    [&requirement.material_id],
                    |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?))
                ).optional().map_err(|e| map_sqlite_error(&self.db_path, e))?;
                let (material_name, stock_unit, unit_cost_rial) = snapshot
                    .ok_or_else(|| RepoError::Storage("Order references a missing or inactive material".to_string()))?;
                let cost = i64::try_from(
                    (i128::from(requirement.quantity_milli) * i128::from(unit_cost_rial) + 500) / 1000
                ).map_err(|_| RepoError::Storage("Material cost exceeds supported Rial range".to_string()))?;
                material_cost_rial = material_cost_rial.checked_add(cost)
                    .ok_or_else(|| RepoError::Storage("Material cost total overflow".to_string()))?;
                tx.execute(
                    "INSERT INTO order_item_materials (id, order_item_id, material_id,
                        material_name_snapshot, stock_unit_snapshot, quantity_milli, unit_cost_rial, created_at)
                     VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
                    params![uuid::Uuid::now_v7().to_string(), item_id, requirement.material_id,
                        material_name, stock_unit, requirement.quantity_milli, unit_cost_rial]
                ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            }
            tx.execute("UPDATE order_items SET material_cost_rial = ?2 WHERE id = ?1",
                params![item_id, material_cost_rial])
                .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        }
        let created = query_order(&tx, &id).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(created)
    }

    fn update_order(&self, order: &UpdateOrder) -> Result<Order, RepoError> {
        if order.id.trim().is_empty() || order.items.is_empty() || order.items.len() > 200 {
            return Err(RepoError::Storage("Order update requires an id and between 1 and 200 items".to_string()));
        }
        if order.discount_rial < 0 || order.tax_rial < 0 {
            return Err(RepoError::Storage("Discount and tax must not be negative".to_string()));
        }
        let mut subtotal: i64 = 0;
        for item in &order.items {
            if item.description.trim().is_empty() || item.description.chars().count() > 240
                || item.quantity_milli <= 0 || item.unit_price_rial < 0 {
                return Err(RepoError::Storage("Order item fields are invalid".to_string()));
            }
            let product = i128::from(item.quantity_milli)
                .checked_mul(i128::from(item.unit_price_rial))
                .ok_or_else(|| RepoError::Storage("Order line total overflow".to_string()))?;
            let line = i64::try_from((product + 500) / 1000)
                .map_err(|_| RepoError::Storage("Order line total exceeds supported Rial range".to_string()))?;
            subtotal = subtotal.checked_add(line)
                .ok_or_else(|| RepoError::Storage("Order subtotal overflow".to_string()))?;
        }
        if order.discount_rial > subtotal {
            return Err(RepoError::Storage("Discount cannot exceed order subtotal".to_string()));
        }
        let total = subtotal.checked_sub(order.discount_rial)
            .and_then(|v| v.checked_add(order.tax_rial))
            .ok_or_else(|| RepoError::Storage("Order total overflow".to_string()))?;

        let mut guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let current: Option<(String, i64)> = tx.query_row(
            "SELECT status, (SELECT COALESCE(SUM(amount_rial), 0) FROM payments WHERE order_id = orders.id AND direction = 'in')
             FROM orders WHERE id = ?1",
            [&order.id], |row| Ok((row.get(0)?, row.get(1)?))
        ).optional().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let (status, paid) = current.ok_or_else(|| RepoError::Storage("Order not found".to_string()))?;
        if status != "draft" {
            return Err(RepoError::Storage("Only draft orders can be edited".to_string()));
        }
        if paid > 0 {
            return Err(RepoError::Storage("An order with recorded payments cannot be edited".to_string()));
        }
        if let Some(customer_id) = order.customer_id.as_deref().map(str::trim).filter(|v| !v.is_empty()) {
            let active: bool = tx.query_row(
                "SELECT EXISTS(SELECT 1 FROM customers WHERE id = ?1 AND archived_at IS NULL)",
                [customer_id], |row| row.get(0)
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            if !active {
                return Err(RepoError::Storage("Customer not found or archived".to_string()));
            }
        }
        tx.execute(
            "UPDATE orders SET customer_id = ?2, subtotal_rial = ?3, discount_rial = ?4,
             tax_rial = ?5, total_rial = ?6, notes = ?7,
             updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
             WHERE id = ?1",
            params![order.id,
                order.customer_id.as_deref().map(str::trim).filter(|v| !v.is_empty()),
                subtotal, order.discount_rial, order.tax_rial, total,
                clean_optional(order.notes.as_deref())]
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.execute("DELETE FROM order_items WHERE order_id = ?1", [&order.id])
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        for item in &order.items {
            let line = i64::try_from((i128::from(item.quantity_milli) * i128::from(item.unit_price_rial) + 500) / 1000)
                .map_err(|_| RepoError::Storage("Order line total exceeds supported Rial range".to_string()))?;
            let item_id = uuid::Uuid::now_v7().to_string();
            tx.execute(
                "INSERT INTO order_items (id, order_id, description, quantity_milli, unit_price_rial,
                 line_total_rial, material_cost_rial, created_at)
                 VALUES (?1, ?2, ?3, ?4, ?5, ?6, 0,
                 strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
                params![item_id, order.id, item.description.trim(),
                    item.quantity_milli, item.unit_price_rial, line]
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            let mut material_cost_rial = 0i64;
            for requirement in &item.materials {
                if requirement.quantity_milli <= 0 {
                    return Err(RepoError::Storage("Required material quantity must be greater than zero".to_string()));
                }
                let snapshot: Option<(String, String, i64)> = tx.query_row(
                    "SELECT name, stock_unit, default_unit_cost_rial FROM materials
                     WHERE id = ?1 AND is_active = 1",
                    [&requirement.material_id],
                    |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?))
                ).optional().map_err(|e| map_sqlite_error(&self.db_path, e))?;
                let (material_name, stock_unit, unit_cost_rial) = snapshot
                    .ok_or_else(|| RepoError::Storage("Order references a missing or inactive material".to_string()))?;
                let cost = i64::try_from(
                    (i128::from(requirement.quantity_milli) * i128::from(unit_cost_rial) + 500) / 1000
                ).map_err(|_| RepoError::Storage("Material cost exceeds supported Rial range".to_string()))?;
                material_cost_rial = material_cost_rial.checked_add(cost)
                    .ok_or_else(|| RepoError::Storage("Material cost total overflow".to_string()))?;
                tx.execute(
                    "INSERT INTO order_item_materials (id, order_item_id, material_id,
                     material_name_snapshot, stock_unit_snapshot, quantity_milli, unit_cost_rial, created_at)
                     VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
                    params![uuid::Uuid::now_v7().to_string(), item_id, requirement.material_id,
                        material_name, stock_unit, requirement.quantity_milli, unit_cost_rial]
                ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            }
            tx.execute("UPDATE order_items SET material_cost_rial = ?2 WHERE id = ?1",
                params![item_id, material_cost_rial])
                .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        }
        let updated = query_order(&tx, &order.id).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(updated)
    }

    fn update_order_status(&self, id: &str, status: &str) -> Result<Order, RepoError> {
        let allowed = ["draft", "confirmed", "in_progress", "completed", "cancelled"];
        if !allowed.contains(&status) {
            return Err(RepoError::Storage("Unsupported order status".to_string()));
        }
        let mut guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let current: String = tx.query_row("SELECT status FROM orders WHERE id = ?1", [id], |row| row.get(0))
            .optional().map_err(|e| map_sqlite_error(&self.db_path, e))?
            .ok_or_else(|| RepoError::Storage("Order not found".to_string()))?;
        let valid = matches!((current.as_str(), status),
            ("draft", "confirmed" | "cancelled") |
            ("confirmed", "in_progress" | "cancelled") |
            ("in_progress", "completed"));
        if !valid {
            return Err(RepoError::Storage(format!("Invalid order status transition: {current} -> {status}")));
        }
        if status == "cancelled" {
            let has_payments: bool = tx.query_row(
                "SELECT COALESCE(SUM(CASE WHEN direction = 'in' THEN amount_rial ELSE -amount_rial END), 0) > 0 FROM payments WHERE order_id = ?1",
                [id], |row| row.get(0)
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            if has_payments {
                return Err(RepoError::Storage(
                    "An order with recorded payments cannot be cancelled until its refund is handled".to_string()
                ));
            }
        }
        if status == "completed" {
            let requirements = {
                let mut stmt = tx.prepare(
                    "SELECT material_id, SUM(quantity_milli), MAX(unit_cost_rial)
                     FROM order_item_materials WHERE order_item_id IN
                        (SELECT id FROM order_items WHERE order_id = ?1)
                     GROUP BY material_id"
                ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
                let rows = stmt.query_map([id], |row| Ok((
                    row.get::<_, String>(0)?, row.get::<_, i64>(1)?, row.get::<_, i64>(2)?
                ))).map_err(|e| map_sqlite_error(&self.db_path, e))?;
                rows.collect::<Result<Vec<_>, _>>()
                    .map_err(|e| map_sqlite_error(&self.db_path, e))?
            };
            for (material_id, quantity, unit_cost) in requirements {
                // Existing orders retain their material snapshots. Archiving a material
                // hides it from new work, but must not invalidate an order already accepted.
                // The material row remains protected by the order_item_materials foreign key.
                let stock: i64 = tx.query_row(
                    "SELECT COALESCE(SUM(quantity_delta_milli), 0)
                     FROM inventory_movements WHERE material_id = ?1",
                    [&material_id], |row| row.get(0)
                ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
                if stock < quantity {
                    return Err(RepoError::Storage(format!(
                        "Insufficient material stock for {material_id}: required {quantity}, available {stock}"
                    )));
                }
                tx.execute(
                    "INSERT INTO inventory_movements (id, material_id, quantity_delta_milli, unit_cost_rial,
                        movement_type, reference_type, reference_id, note, occurred_at)
                     VALUES (?1, ?2, ?3, ?4, 'consumption', 'order', ?5, 'Order completion',
                        strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
                    params![uuid::Uuid::now_v7().to_string(), material_id, -quantity, unit_cost, id]
                ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            }
        }
        tx.execute(
            "UPDATE orders SET status = ?2, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                completed_at = CASE WHEN ?2 = 'completed' THEN strftime('%Y-%m-%dT%H:%M:%fZ', 'now') ELSE completed_at END
             WHERE id = ?1",
            params![id, status]
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let updated = query_order(&tx, id).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(updated)
    }

    fn get_financial_summary(&self) -> Result<FinancialSummary, RepoError> {
        let guard = self.conn.lock()
            .map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let (completed_orders_count, completed_revenue_rial, material_cost_rial, order_cost_rial,
            standalone_income_rial, customer_receipts_rial, cash_outflows_rial, refunds_rial,
            operating_expenses_rial, outstanding_order_balance_rial) =
            conn.query_row(
                "SELECT
                    (SELECT COUNT(*) FROM orders WHERE status = 'completed'),
                    (SELECT COALESCE(SUM(total_rial), 0) FROM orders WHERE status = 'completed'),
                    (SELECT COALESCE(SUM(oi.material_cost_rial), 0)
                     FROM order_items oi JOIN orders o ON o.id = oi.order_id
                     WHERE o.status = 'completed'),
                    (SELECT COALESCE(SUM(oc.amount_rial), 0)
                     FROM order_cost_items oc JOIN orders o ON o.id = oc.order_id
                     WHERE o.status = 'completed'),
                    (SELECT COALESCE(SUM(amount_rial), 0) FROM payments
                     WHERE direction = 'in' AND order_id IS NULL),
                    (SELECT COALESCE(SUM(amount_rial), 0) FROM payments WHERE direction = 'in'),
                    (SELECT COALESCE(SUM(amount_rial), 0) FROM payments WHERE direction = 'out'),
                    (SELECT COALESCE(SUM(amount_rial), 0) FROM payments
                     WHERE direction = 'out' AND category = 'refund'),
                    (SELECT COALESCE(SUM(amount_rial), 0) FROM payments
                     WHERE direction = 'out' AND category IS NOT NULL
                       AND length(trim(category)) > 0
                       AND trim(category) NOT IN ('material_purchase', 'refund')),
                    (SELECT COALESCE(SUM(MAX(o.total_rial - COALESCE((
                        SELECT SUM(CASE WHEN p.direction = 'in' THEN p.amount_rial ELSE -p.amount_rial END)
                        FROM payments p WHERE p.order_id = o.id
                    ), 0), 0)), 0) FROM orders o WHERE o.status <> 'cancelled')",
                [],
                |row| Ok((
                    row.get::<_, i64>(0)?, row.get::<_, i64>(1)?, row.get::<_, i64>(2)?,
                    row.get::<_, i64>(3)?, row.get::<_, i64>(4)?, row.get::<_, i64>(5)?,
                    row.get::<_, i64>(6)?, row.get::<_, i64>(7)?, row.get::<_, i64>(8)?,
                    row.get::<_, i64>(9)?,
                )),
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let gross_profit_rial = completed_revenue_rial.checked_sub(material_cost_rial)
            .and_then(|value| value.checked_sub(order_cost_rial))
            .ok_or_else(|| RepoError::Storage("Gross profit calculation overflow".to_string()))?;
        let net_profit_rial = gross_profit_rial.checked_add(standalone_income_rial)
            .and_then(|value| value.checked_sub(operating_expenses_rial))
            .and_then(|value| value.checked_sub(refunds_rial))
            .ok_or_else(|| RepoError::Storage("Net profit calculation overflow".to_string()))?;
        Ok(FinancialSummary {
            completed_orders_count, completed_revenue_rial, material_cost_rial, order_cost_rial,
            standalone_income_rial, gross_profit_rial, customer_receipts_rial, cash_outflows_rial,
            operating_expenses_rial, refunds_rial, net_profit_rial, outstanding_order_balance_rial,
        })
    }

    fn list_order_payments(&self, order_id: &str) -> Result<Vec<Payment>, RepoError> {
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let mut stmt = conn.prepare(
            "SELECT id, order_id, direction, amount_rial, payment_method, category, reference, note, paid_at, created_at
             FROM payments WHERE order_id = ?1 ORDER BY paid_at DESC, created_at DESC"
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let rows = stmt.query_map([order_id], payment_from_row)
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        rows.collect::<Result<Vec<_>, _>>().map_err(|e| map_sqlite_error(&self.db_path, e))
    }

    fn record_order_payment(&self, payment: &NewPayment) -> Result<Order, RepoError> {
        if payment.amount_rial <= 0 {
            return Err(RepoError::Storage("Payment amount must be greater than zero Rial".to_string()));
        }
        if !["cash", "card", "transfer", "other"].contains(&payment.payment_method.as_str()) {
            return Err(RepoError::Storage("Unsupported payment method".to_string()));
        }
        let mut guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let order_total: i64 = tx.query_row(
            "SELECT total_rial FROM orders WHERE id = ?1 AND status <> 'cancelled'",
            [&payment.order_id], |row| row.get(0)
        ).optional().map_err(|e| map_sqlite_error(&self.db_path, e))?
         .ok_or_else(|| RepoError::Storage("Order not found or cancelled".to_string()))?;
        let paid: i64 = tx.query_row(
            "SELECT COALESCE(SUM(CASE WHEN direction = 'in' THEN amount_rial ELSE -amount_rial END), 0)
             FROM payments WHERE order_id = ?1",
            [&payment.order_id], |row| row.get(0)
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let next_paid = paid.checked_add(payment.amount_rial)
            .ok_or_else(|| RepoError::Storage("Payment total overflow".to_string()))?;
        if next_paid > order_total {
            return Err(RepoError::Storage("Payment exceeds the remaining order balance".to_string()));
        }
        tx.execute(
            "INSERT INTO payments (id, order_id, direction, amount_rial, payment_method, category, reference, note, paid_at, created_at)
             VALUES (?1, ?2, 'in', ?3, ?4, NULL, ?5, ?6,
                COALESCE(?7, strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![uuid::Uuid::now_v7().to_string(), payment.order_id, payment.amount_rial,
                payment.payment_method, clean_optional(payment.reference.as_deref()),
                clean_optional(payment.note.as_deref()),
                clean_optional(payment.paid_at.as_deref())]
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let updated = query_order(&tx, &payment.order_id).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(updated)
    }

    fn record_order_refund(&self, refund: &NewRefund) -> Result<Order, RepoError> {
        if refund.order_id.trim().is_empty() || refund.amount_rial <= 0 {
            return Err(RepoError::Storage("Refund order id and positive amount are required".into()));
        }
        if !["cash", "card", "transfer", "other"].contains(&refund.payment_method.as_str()) {
            return Err(RepoError::Storage("Unsupported refund payment method".into()));
        }
        let mut guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".into()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let order_exists: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM orders WHERE id = ?1)",
            [&refund.order_id], |row| row.get(0)
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if !order_exists { return Err(RepoError::Storage("Order not found".into())); }
        let refundable: i64 = tx.query_row(
            "SELECT COALESCE(SUM(CASE WHEN direction = 'in' THEN amount_rial ELSE -amount_rial END), 0)
             FROM payments WHERE order_id = ?1",
            [&refund.order_id], |row| row.get(0)
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if refund.amount_rial > refundable {
            return Err(RepoError::Storage(format!(
                "Refund exceeds the refundable balance: requested {}, available {} Rial",
                refund.amount_rial, refundable
            )));
        }
        tx.execute(
            "INSERT INTO payments (id, order_id, direction, amount_rial, payment_method, category,
                reference, note, paid_at, created_at)
             VALUES (?1, ?2, 'out', ?3, ?4, 'refund', NULL, ?5,
                COALESCE(?6, strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![uuid::Uuid::now_v7().to_string(), refund.order_id, refund.amount_rial,
                refund.payment_method, clean_optional(refund.note.as_deref()),
                clean_optional(refund.paid_at.as_deref())],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let updated = query_order(&tx, &refund.order_id).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(updated)
    }

    fn record_cash_outflow(&self, outflow: &NewCashOutflow) -> Result<Payment, RepoError> {
        if outflow.amount_rial <= 0 {
            return Err(RepoError::Storage("Cash outflow amount must be greater than zero Rial".to_string()));
        }
        if !["cash", "card", "transfer", "other"].contains(&outflow.payment_method.as_str()) {
            return Err(RepoError::Storage("Unsupported payment method".to_string()));
        }
        let category = outflow.category.trim();
        if category.is_empty() || category.chars().count() > 60 {
            return Err(RepoError::Storage("Cash outflow category must contain 1 to 60 characters".to_string()));
        }
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let id = uuid::Uuid::now_v7().to_string();
        conn.execute(
            "INSERT INTO payments (id, order_id, direction, amount_rial, payment_method, category, reference, note, paid_at, created_at)
             VALUES (?1, NULL, 'out', ?2, ?3, ?4, ?5, ?6,
                COALESCE(?7, strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![id, outflow.amount_rial, outflow.payment_method, category,
                clean_optional(outflow.reference.as_deref()), clean_optional(outflow.note.as_deref()),
                clean_optional(outflow.paid_at.as_deref())]
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        conn.query_row(
            "SELECT id, order_id, direction, amount_rial, payment_method, category, reference, note, paid_at, created_at
             FROM payments WHERE id = ?1",
            [&id], payment_from_row
        ).map_err(|e| map_sqlite_error(&self.db_path, e))
    }

    fn list_cash_outflows(&self) -> Result<Vec<Payment>, RepoError> {
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let mut stmt = conn.prepare(
            "SELECT id, order_id, direction, amount_rial, payment_method, category, reference, note, paid_at, created_at
             FROM payments WHERE direction = 'out' ORDER BY paid_at DESC, created_at DESC"
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let rows = stmt.query_map([], payment_from_row)
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        rows.collect::<Result<Vec<_>, _>>().map_err(|e| map_sqlite_error(&self.db_path, e))
    }

    fn record_cash_inflow(&self, inflow: &NewCashInflow) -> Result<Payment, RepoError> {
        if inflow.amount_rial <= 0 {
            return Err(RepoError::Storage("Cash inflow amount must be greater than zero Rial".to_string()));
        }
        if !["cash", "card", "transfer", "other"].contains(&inflow.payment_method.as_str()) {
            return Err(RepoError::Storage("Unsupported payment method".to_string()));
        }
        let category = inflow.category.trim();
        if category.is_empty() || category.chars().count() > 60 {
            return Err(RepoError::Storage("Cash inflow category must contain 1 to 60 characters".to_string()));
        }
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let id = uuid::Uuid::now_v7().to_string();
        conn.execute(
            "INSERT INTO payments (id, order_id, direction, amount_rial, payment_method, category, reference, note, paid_at, created_at)
             VALUES (?1, NULL, 'in', ?2, ?3, ?4, ?5, ?6,
                COALESCE(?7, strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![id, inflow.amount_rial, inflow.payment_method, category,
                clean_optional(inflow.reference.as_deref()), clean_optional(inflow.note.as_deref()),
                clean_optional(inflow.paid_at.as_deref())]
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        conn.query_row(
            "SELECT id, order_id, direction, amount_rial, payment_method, category, reference, note, paid_at, created_at
             FROM payments WHERE id = ?1",
            [&id], payment_from_row
        ).map_err(|e| map_sqlite_error(&self.db_path, e))
    }

    fn list_cash_inflows(&self) -> Result<Vec<Payment>, RepoError> {
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let mut stmt = conn.prepare(
            "SELECT id, order_id, direction, amount_rial, payment_method, category, reference, note, paid_at, created_at
             FROM payments WHERE direction = 'in' AND order_id IS NULL ORDER BY paid_at DESC, created_at DESC"
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let rows = stmt.query_map([], payment_from_row)
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        rows.collect::<Result<Vec<_>, _>>().map_err(|e| map_sqlite_error(&self.db_path, e))
    }

    fn replace_order_costs(&self, order_id: &str, costs: &[NewOrderCost]) -> Result<Vec<OrderCost>, RepoError> {
        let order_id = order_id.trim();
        if order_id.is_empty() || order_id.len() > 80 {
            return Err(RepoError::Storage("Order id is invalid".to_string()));
        }
        for cost in costs {
            if cost.order_id != order_id
                || !["cutting", "engraving", "labor", "overhead", "other"].contains(&cost.cost_type.as_str())
                || cost.amount_rial < 0
                || cost.description.trim().is_empty()
                || cost.description.chars().count() > 300
            {
                return Err(RepoError::Storage("Order cost contains invalid order, category, description, or amount".to_string()));
            }
        }
        let mut guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let status: String = tx.query_row(
            "SELECT status FROM orders WHERE id = ?1", [order_id], |row| row.get(0)
        ).optional().map_err(|e| map_sqlite_error(&self.db_path, e))?
         .ok_or_else(|| RepoError::Storage("Order not found".to_string()))?;
        let payment_count: i64 = tx.query_row(
            "SELECT COUNT(*) FROM payments WHERE order_id = ?1", [order_id], |row| row.get(0)
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if status != "draft" || payment_count > 0 {
            return Err(RepoError::Storage("Order costs can only be edited while the order is a draft with no payment history".to_string()));
        }
        tx.execute("DELETE FROM order_cost_items WHERE order_id = ?1", [order_id])
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        for cost in costs.iter().filter(|cost| cost.amount_rial > 0) {
            tx.execute(
                "INSERT INTO order_cost_items (id, order_id, cost_type, description, amount_rial, created_at)
                 VALUES (?1, ?2, ?3, ?4, ?5, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
                params![uuid::Uuid::now_v7().to_string(), order_id, cost.cost_type, cost.description.trim(), cost.amount_rial]
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        }
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        drop(guard);
        self.list_order_costs(order_id)
    }

    fn list_order_costs(&self, order_id: &str) -> Result<Vec<OrderCost>, RepoError> {
        let order_id = order_id.trim();
        if order_id.is_empty() || order_id.len() > 80 {
            return Err(RepoError::Storage("Order id is invalid".to_string()));
        }
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".to_string()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let mut stmt = conn.prepare(
            "SELECT id, order_id, cost_type, description, amount_rial, created_at
             FROM order_cost_items WHERE order_id = ?1 ORDER BY created_at, id"
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let rows = stmt.query_map([order_id], order_cost_from_row)
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        rows.collect::<Result<Vec<_>, _>>().map_err(|e| map_sqlite_error(&self.db_path, e))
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

    fn list_products(&self, search: Option<&str>) -> Result<Vec<Product>, RepoError> {
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".into()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let term = search.map(str::trim).filter(|value| !value.is_empty());
        let mut stmt = conn.prepare(
            "SELECT id, sku, name, description, specifications_json, material_id,
                    material_quantity_milli, base_price_rial, created_at, updated_at
             FROM products
             WHERE archived_at IS NULL
               AND (?1 IS NULL OR name LIKE '%' || ?1 || '%' OR sku LIKE '%' || ?1 || '%')
             ORDER BY name COLLATE NOCASE, id"
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let rows = stmt.query_map([term], product_from_row)
            .map_err(|e| map_sqlite_error(&self.db_path, e))?;
        rows.collect::<Result<Vec<_>, _>>().map_err(|e| map_sqlite_error(&self.db_path, e))
    }

    fn create_product(&self, product: &NewProduct) -> Result<Product, RepoError> {
        validate_product_input(
            product.sku.as_deref(), &product.name, product.specifications_json.as_str(),
            product.material_quantity_milli, product.base_price_rial,
        )?;
        let id = uuid::Uuid::now_v7().to_string();
        let sku = clean_optional(product.sku.as_deref());
        let name = product.name.trim();
        let description = clean_optional(product.description.as_deref());
        let material_id = clean_optional(product.material_id.as_deref());
        let mut guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".into()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if let Some(material_id) = material_id.as_deref() {
            let active: bool = tx.query_row(
                "SELECT EXISTS(SELECT 1 FROM materials WHERE id = ?1 AND is_active = 1)",
                [material_id], |row| row.get(0)
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            if !active { return Err(RepoError::Storage("Product references a missing or inactive material".into())); }
        }
        tx.execute(
            "INSERT INTO products (id, sku, name, description, specifications_json, material_id,
                material_quantity_milli, base_price_rial, created_at, updated_at)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8,
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
            params![id, sku, name, description, product.specifications_json, material_id,
                product.material_quantity_milli, product.base_price_rial],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        let created = query_product(&tx, &id).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(created)
    }

    fn update_product(&self, product: &ProductUpdate) -> Result<Product, RepoError> {
        validate_product_input(
            product.sku.as_deref(), &product.name, product.specifications_json.as_str(),
            product.material_quantity_milli, product.base_price_rial,
        )?;
        if product.id.trim().is_empty() || product.id.len() > 64 {
            return Err(RepoError::Storage("Product id is invalid".into()));
        }
        let sku = clean_optional(product.sku.as_deref());
        let name = product.name.trim();
        let description = clean_optional(product.description.as_deref());
        let material_id = clean_optional(product.material_id.as_deref());
        let mut guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".into()))?;
        let conn = guard.as_mut().ok_or(RepoError::Closed)?;
        let tx = conn.transaction().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if let Some(material_id) = material_id.as_deref() {
            let active: bool = tx.query_row(
                "SELECT EXISTS(SELECT 1 FROM materials WHERE id = ?1 AND is_active = 1)",
                [material_id], |row| row.get(0)
            ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
            if !active { return Err(RepoError::Storage("Product references a missing or inactive material".into())); }
        }
        let changed = tx.execute(
            "UPDATE products SET sku = ?2, name = ?3, description = ?4, specifications_json = ?5,
                material_id = ?6, material_quantity_milli = ?7, base_price_rial = ?8,
                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
             WHERE id = ?1 AND archived_at IS NULL",
            params![product.id, sku, name, description, product.specifications_json, material_id,
                product.material_quantity_milli, product.base_price_rial],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if changed != 1 { return Err(RepoError::Storage("Product not found or already archived".into())); }
        let updated = query_product(&tx, &product.id).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        tx.commit().map_err(|e| map_sqlite_error(&self.db_path, e))?;
        Ok(updated)
    }

    fn archive_product(&self, id: &str) -> Result<(), RepoError> {
        if id.trim().is_empty() || id.len() > 64 {
            return Err(RepoError::Storage("Product id is invalid".into()));
        }
        let guard = self.conn.lock().map_err(|_| RepoError::Storage("Repository lock poisoned".into()))?;
        let conn = guard.as_ref().ok_or(RepoError::Closed)?;
        let changed = conn.execute(
            "UPDATE products SET archived_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
             WHERE id = ?1 AND archived_at IS NULL",
            [id],
        ).map_err(|e| map_sqlite_error(&self.db_path, e))?;
        if changed != 1 { return Err(RepoError::Storage("Product not found or already archived".into())); }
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


fn product_from_row(row: &rusqlite::Row<'_>) -> rusqlite::Result<Product> {
    Ok(Product {
        id: row.get(0)?,
        sku: row.get(1)?,
        name: row.get(2)?,
        description: row.get(3)?,
        specifications_json: row.get(4)?,
        material_id: row.get(5)?,
        material_quantity_milli: row.get(6)?,
        base_price_rial: row.get(7)?,
        created_at: row.get(8)?,
        updated_at: row.get(9)?,
    })
}

fn query_product(conn: &Connection, id: &str) -> rusqlite::Result<Product> {
    conn.query_row(
        "SELECT id, sku, name, description, specifications_json, material_id,
                material_quantity_milli, base_price_rial, created_at, updated_at
         FROM products WHERE id = ?1",
        [id], product_from_row
    )
}

fn validate_product_input(
    sku: Option<&str>,
    name: &str,
    specifications_json: &str,
    material_quantity_milli: Option<i64>,
    base_price_rial: Option<i64>,
) -> Result<(), RepoError> {
    if name.trim().is_empty() || name.trim().chars().count() > 200 {
        return Err(RepoError::Storage("Product name must contain 1 to 200 characters".into()));
    }
    if sku.is_some_and(|value| value.trim().is_empty() || value.trim().chars().count() > 80) {
        return Err(RepoError::Storage("Product SKU must contain 1 to 80 characters when provided".into()));
    }
    if material_quantity_milli.is_some_and(|value| value < 0)
        || base_price_rial.is_some_and(|value| value < 0) {
        return Err(RepoError::Storage("Product quantity and base price cannot be negative".into()));
    }
    let specs: serde_json::Value = serde_json::from_str(specifications_json)
        .map_err(|_| RepoError::Storage("Product specifications must be valid JSON".into()))?;
    if !specs.is_object() {
        return Err(RepoError::Storage("Product specifications must be a JSON object".into()));
    }
    Ok(())
}

fn material_from_row(row: &rusqlite::Row<'_>) -> rusqlite::Result<Material> {
    Ok(Material {
        id: row.get(0)?,
        name: row.get(1)?,
        material_type: row.get(2)?,
        thickness_microns: row.get(3)?,
        stock_unit: row.get(4)?,
        reorder_level_milli: row.get(5)?,
        default_unit_cost_rial: row.get(6)?,
        stock_quantity_milli: row.get(7)?,
        created_at: row.get(8)?,
        updated_at: row.get(9)?,
    })
}

fn query_material(conn: &Connection, id: &str) -> rusqlite::Result<Material> {
    conn.query_row(
        "SELECT m.id, m.name, m.material_type, m.thickness_microns, m.stock_unit,
                m.reorder_level_milli, m.default_unit_cost_rial,
                COALESCE((SELECT SUM(im.quantity_delta_milli)
                          FROM inventory_movements im WHERE im.material_id = m.id), 0),
                m.created_at, m.updated_at
         FROM materials m WHERE m.id = ?1",
        [id], material_from_row
    )
}

fn validate_material(name: &str, material_type: &str, thickness_microns: Option<i64>,
    stock_unit: &str, reorder_level_milli: i64, default_unit_cost_rial: i64) -> Result<(), RepoError> {
    if name.trim().is_empty() || name.trim().chars().count() > 120 {
        return Err(RepoError::Storage("Material name must contain 1 to 120 characters".to_string()));
    }
    if material_type.trim().is_empty() || material_type.trim().chars().count() > 60 {
        return Err(RepoError::Storage("Material type must contain 1 to 60 characters".to_string()));
    }
    if thickness_microns.is_some_and(|value| value <= 0) {
        return Err(RepoError::Storage("Material thickness must be positive".to_string()));
    }
    if !["sheet", "meter", "piece"].contains(&stock_unit) {
        return Err(RepoError::Storage("Unsupported material stock unit".to_string()));
    }
    if reorder_level_milli < 0 || default_unit_cost_rial < 0 {
        return Err(RepoError::Storage("Reorder level and unit cost cannot be negative".to_string()));
    }
    Ok(())
}

fn validate_movement(movement: &NewInventoryMovement) -> Result<(), RepoError> {
    if movement.quantity_delta_milli == 0 || movement.unit_cost_rial < 0 {
        return Err(RepoError::Storage("Inventory quantity must be non-zero and unit cost cannot be negative".to_string()));
    }
    match movement.movement_type.as_str() {
        "purchase" | "return" if movement.quantity_delta_milli <= 0 =>
            Err(RepoError::Storage("Purchase and return movements must increase stock".to_string())),
        "consumption" if movement.quantity_delta_milli >= 0 =>
            Err(RepoError::Storage("Consumption movements must decrease stock".to_string())),
        "purchase" | "return" | "consumption" | "adjustment" => Ok(()),
        _ => Err(RepoError::Storage("Unsupported inventory movement type".to_string())),
    }
}

fn customer_from_row(row: &rusqlite::Row<'_>) -> rusqlite::Result<Customer> {
    Ok(Customer {
        id: row.get(0)?,
        full_name: row.get(1)?,
        phone: row.get(2)?,
        email: row.get(3)?,
        notes: row.get(4)?,
        created_at: row.get(5)?,
        updated_at: row.get(6)?,
    })
}


fn query_order(conn: &Connection, id: &str) -> rusqlite::Result<Order> {
    let mut order = conn.query_row(
        "SELECT o.id, o.order_number, o.customer_id, c.full_name, o.status,
                o.subtotal_rial, o.discount_rial, o.tax_rial, o.total_rial,
                COALESCE((SELECT SUM(CASE WHEN p.direction = 'in' THEN p.amount_rial ELSE -p.amount_rial END) FROM payments p WHERE p.order_id = o.id), 0),
                o.notes, o.created_at, o.updated_at, o.completed_at
         FROM orders o LEFT JOIN customers c ON c.id = o.customer_id WHERE o.id = ?1",
        [id],
        |row| {
            let total: i64 = row.get(8)?;
            let paid: i64 = row.get(9)?;
            Ok(Order {
                id: row.get(0)?, order_number: row.get(1)?, customer_id: row.get(2)?,
                customer_name: row.get(3)?, status: row.get(4)?, subtotal_rial: row.get(5)?,
                discount_rial: row.get(6)?, tax_rial: row.get(7)?, total_rial: total,
                paid_rial: paid, balance_rial: total - paid, notes: row.get(10)?,
                created_at: row.get(11)?, updated_at: row.get(12)?, completed_at: row.get(13)?,
                items: Vec::new(),
            })
        },
    )?;
    let mut stmt = conn.prepare(
        "SELECT id, description, quantity_milli, unit_price_rial, line_total_rial, material_cost_rial
         FROM order_items WHERE order_id = ?1 ORDER BY rowid"
    )?;
    order.items = stmt.query_map([id], |row| Ok(OrderItem {
        id: row.get(0)?, description: row.get(1)?, quantity_milli: row.get(2)?,
        unit_price_rial: row.get(3)?, line_total_rial: row.get(4)?, material_cost_rial: row.get(5)?,
        materials: Vec::new(),
    }))?.collect::<Result<Vec<_>, _>>()?;
    for item in &mut order.items {
        let mut material_stmt = conn.prepare(
            "SELECT material_id, material_name_snapshot, stock_unit_snapshot, quantity_milli, unit_cost_rial
             FROM order_item_materials WHERE order_item_id = ?1 ORDER BY rowid"
        )?;
        item.materials = material_stmt.query_map([&item.id], |row| Ok(super::OrderItemMaterialSnapshot {
            material_id: row.get(0)?,
            material_name: row.get(1)?,
            stock_unit: row.get(2)?,
            quantity_milli: row.get(3)?,
            unit_cost_rial: row.get(4)?,
        }))?.collect::<Result<Vec<_>, _>>()?;
    }
    Ok(order)
}

fn order_cost_from_row(row: &rusqlite::Row<'_>) -> rusqlite::Result<OrderCost> {
    Ok(OrderCost {
        id: row.get(0)?,
        order_id: row.get(1)?,
        cost_type: row.get(2)?,
        description: row.get(3)?,
        amount_rial: row.get(4)?,
        created_at: row.get(5)?,
    })
}

fn payment_from_row(row: &rusqlite::Row<'_>) -> rusqlite::Result<Payment> {
    Ok(Payment {
        id: row.get(0)?, order_id: row.get(1)?, direction: row.get(2)?,
        amount_rial: row.get(3)?, payment_method: row.get(4)?, category: row.get(5)?,
        reference: row.get(6)?, note: row.get(7)?, paid_at: row.get(8)?, created_at: row.get(9)?,
    })
}

fn clean_optional(value: Option<&str>) -> Option<String> {
    value.map(str::trim).filter(|value| !value.is_empty()).map(str::to_string)
}

fn validate_customer(full_name: &str, email: Option<&str>) -> Result<(), RepoError> {
    if full_name.is_empty() {
        return Err(RepoError::Storage("Customer name must not be empty".to_string()));
    }
    if full_name.chars().count() > 160 {
        return Err(RepoError::Storage("Customer name must be at most 160 characters".to_string()));
    }
    if let Some(email) = email.map(str::trim).filter(|value| !value.is_empty()) {
        if email.len() > 254 || !email.contains('@') || email.starts_with('@') || email.ends_with('@') {
            return Err(RepoError::Storage("Customer email address is invalid".to_string()));
        }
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
