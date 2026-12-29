//! Additive v2 schema for the management and financial workstream.
//! Monetary columns are integer Rial; quantities use milli-units (1 unit = 1,000).
pub const MANAGEMENT_SCHEMA_V2: &str = r#"
CREATE TABLE IF NOT EXISTS customers (
    id              TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
    name            TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 200),
    phone           TEXT,
    email           TEXT,
    address         TEXT,
    notes           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    archived_at     TEXT,
    CHECK (phone IS NULL OR length(trim(phone)) BETWEEN 3 AND 40),
    CHECK (email IS NULL OR length(trim(email)) <= 254)
);
CREATE INDEX IF NOT EXISTS idx_customers_name ON customers(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone) WHERE phone IS NOT NULL;

CREATE TABLE IF NOT EXISTS materials (
    id                      TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
    name                    TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 160),
    material_type           TEXT NOT NULL CHECK (length(trim(material_type)) BETWEEN 1 AND 80),
    thickness_microns       INTEGER CHECK (thickness_microns IS NULL OR thickness_microns > 0),
    stock_unit              TEXT NOT NULL CHECK (length(trim(stock_unit)) BETWEEN 1 AND 24),
    unit_cost_rial          INTEGER CHECK (unit_cost_rial IS NULL OR unit_cost_rial >= 0),
    entry_currency          TEXT NOT NULL DEFAULT 'IRT' CHECK (entry_currency IN ('IRT','IRR')),
    low_stock_milli         INTEGER CHECK (low_stock_milli IS NULL OR low_stock_milli >= 0),
    is_active               INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_materials_active_name ON materials(is_active, name COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS products (
    id                  TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
    sku                 TEXT UNIQUE,
    name                TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 200),
    description         TEXT,
    specifications_json TEXT NOT NULL DEFAULT '{}',
    material_id         TEXT REFERENCES materials(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    material_quantity_milli INTEGER CHECK (material_quantity_milli IS NULL OR material_quantity_milli >= 0),
    base_price_rial     INTEGER CHECK (base_price_rial IS NULL OR base_price_rial >= 0),
    entry_currency      TEXT NOT NULL DEFAULT 'IRT' CHECK (entry_currency IN ('IRT','IRR')),
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    archived_at         TEXT,
    CHECK (sku IS NULL OR length(trim(sku)) BETWEEN 1 AND 80)
);
CREATE INDEX IF NOT EXISTS idx_products_name ON products(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_products_material ON products(material_id);

CREATE TABLE IF NOT EXISTS orders (
    id              TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
    order_number    TEXT NOT NULL UNIQUE CHECK (length(trim(order_number)) BETWEEN 1 AND 64),
    customer_id     TEXT REFERENCES customers(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    status          TEXT NOT NULL DEFAULT 'draft'
                    CHECK (status IN ('draft','quoted','confirmed','in_production','ready','completed','cancelled')),
    notes           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    archived_at     TEXT
);
CREATE INDEX IF NOT EXISTS idx_orders_customer_created ON orders(customer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status_created ON orders(status, created_at DESC);

CREATE TABLE IF NOT EXISTS order_items (
    id                              TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
    order_id                        TEXT NOT NULL REFERENCES orders(id) ON UPDATE RESTRICT ON DELETE CASCADE,
    product_id                      TEXT REFERENCES products(id) ON UPDATE RESTRICT ON DELETE SET NULL,
    description_snapshot            TEXT NOT NULL CHECK (length(trim(description_snapshot)) BETWEEN 1 AND 500),
    quantity_milli                  INTEGER NOT NULL CHECK (quantity_milli > 0),
    unit_price_rial                 INTEGER NOT NULL CHECK (unit_price_rial >= 0),
    line_total_rial                 INTEGER NOT NULL CHECK (line_total_rial >= 0),
    material_cost_rial              INTEGER CHECK (material_cost_rial IS NULL OR material_cost_rial >= 0),
    cutting_length_mm               INTEGER CHECK (cutting_length_mm IS NULL OR cutting_length_mm >= 0),
    engraving_time_ms                INTEGER CHECK (engraving_time_ms IS NULL OR engraving_time_ms >= 0),
    cutting_rate_rial_per_meter      INTEGER CHECK (cutting_rate_rial_per_meter IS NULL OR cutting_rate_rial_per_meter >= 0),
    engraving_rate_rial_per_minute   INTEGER CHECK (engraving_rate_rial_per_minute IS NULL OR engraving_rate_rial_per_minute >= 0),
    additional_cost_rial             INTEGER NOT NULL DEFAULT 0 CHECK (additional_cost_rial >= 0),
    created_at                       TEXT NOT NULL,
    CHECK (line_total_rial >= 0)
);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_product ON order_items(product_id);

CREATE TABLE IF NOT EXISTS payments (
    id                  TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
    order_id            TEXT NOT NULL REFERENCES orders(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    direction           TEXT NOT NULL CHECK (direction IN ('receipt','refund')),
    amount_rial         INTEGER NOT NULL CHECK (amount_rial > 0),
    entry_currency      TEXT NOT NULL CHECK (entry_currency IN ('IRT','IRR')),
    method              TEXT,
    reference           TEXT,
    related_payment_id  TEXT REFERENCES payments(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    paid_at             TEXT NOT NULL,
    created_at          TEXT NOT NULL,
    CHECK ((direction = 'receipt' AND related_payment_id IS NULL) OR
           (direction = 'refund' AND related_payment_id IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_payments_order_paid ON payments(order_id, paid_at);

CREATE TABLE IF NOT EXISTS inventory_movements (
    id                      TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
    material_id             TEXT NOT NULL REFERENCES materials(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    movement_type           TEXT NOT NULL CHECK (movement_type IN ('receipt','consumption','adjustment','reversal')),
    quantity_delta_milli    INTEGER NOT NULL CHECK (quantity_delta_milli <> 0),
    unit_cost_rial          INTEGER CHECK (unit_cost_rial IS NULL OR unit_cost_rial >= 0),
    order_item_id           TEXT REFERENCES order_items(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    reference               TEXT,
    notes                   TEXT,
    created_at              TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_inventory_material_created ON inventory_movements(material_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_inventory_order_item ON inventory_movements(order_item_id) WHERE order_item_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS financial_transactions (
    id                  TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
    kind                TEXT NOT NULL CHECK (kind IN ('income','expense','refund')),
    amount_rial         INTEGER NOT NULL CHECK (amount_rial > 0),
    entry_currency      TEXT NOT NULL CHECK (entry_currency IN ('IRT','IRR')),
    category            TEXT NOT NULL CHECK (length(trim(category)) BETWEEN 1 AND 100),
    description         TEXT,
    order_id            TEXT REFERENCES orders(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    payment_id          TEXT UNIQUE REFERENCES payments(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    occurred_at         TEXT NOT NULL,
    created_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_financial_kind_occurred ON financial_transactions(kind, occurred_at);
CREATE INDEX IF NOT EXISTS idx_financial_order ON financial_transactions(order_id) WHERE order_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS order_cost_items (
    id                  TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
    order_id            TEXT NOT NULL REFERENCES orders(id) ON UPDATE RESTRICT ON DELETE CASCADE,
    order_item_id       TEXT REFERENCES order_items(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    material_id         TEXT REFERENCES materials(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    cost_type           TEXT NOT NULL CHECK (cost_type IN ('material','cutting','engraving','labor','overhead','other')),
    description         TEXT NOT NULL CHECK (length(trim(description)) BETWEEN 1 AND 300),
    amount_rial         INTEGER NOT NULL CHECK (amount_rial >= 0),
    created_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_order_cost_order ON order_cost_items(order_id);

CREATE TABLE IF NOT EXISTS pricing_rates (
    id                  TEXT PRIMARY KEY NOT NULL CHECK (length(trim(id)) BETWEEN 1 AND 64),
    operation_kind      TEXT NOT NULL CHECK (operation_kind IN ('cutting','engraving')),
    billing_unit        TEXT NOT NULL CHECK (billing_unit IN ('per_meter','per_minute')),
    rate_rial           INTEGER CHECK (rate_rial IS NULL OR rate_rial >= 0),
    entry_currency      TEXT NOT NULL DEFAULT 'IRT' CHECK (entry_currency IN ('IRT','IRR')),
    is_enabled          INTEGER NOT NULL DEFAULT 1 CHECK (is_enabled IN (0,1)),
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    UNIQUE(operation_kind, billing_unit),
    CHECK ((operation_kind = 'cutting' AND billing_unit = 'per_meter') OR
           (operation_kind = 'engraving' AND billing_unit = 'per_minute'))
);
"#;
