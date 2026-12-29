//! Inventory ledger persistence across a full SQLite repository close/reopen cycle.

use lasercalc_desktop::repository::{
    AppRepository, NewMaterial, SqliteLocalRepository,
};
use rusqlite::Connection;
use std::fs;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

struct TempDataRoot(PathBuf);

impl TempDataRoot {
    fn new() -> Self {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .expect("system clock should be after UNIX epoch")
            .as_nanos();
        let path = std::env::temp_dir().join(format!(
            "lasercalc-inventory-reopen-{}-{nonce}",
            std::process::id()
        ));
        fs::create_dir_all(&path).expect("create temporary data root");
        Self(path)
    }

    fn path(&self) -> &std::path::Path {
        &self.0
    }
}

impl Drop for TempDataRoot {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

#[test]
fn opening_stock_and_ledger_survive_repository_close_and_reopen() {
    let root = TempDataRoot::new();
    let repo = SqliteLocalRepository::open_in_data_root(root.path())
        .expect("open first repository");

    let created = repo
        .create_material_with_opening_stock(
            &NewMaterial {
                name: "Persistence MDF 3mm".to_string(),
                material_type: "mdf".to_string(),
                thickness_microns: Some(3000),
                stock_unit: "sheet".to_string(),
                reorder_level_milli: 1000,
                default_unit_cost_rial: 925_000,
            },
            3500,
            Some("Initial stock persistence test"),
        )
        .expect("create material and opening stock atomically");

    assert_eq!(created.stock_quantity_milli, 3500);
    let db_path = repo.db_path().to_path_buf();
    repo.close().expect("close first repository");
    drop(repo);

    // A fresh repository instance must recover stock from the persisted ledger,
    // not from in-memory state or a frontend cache.
    let reopened = SqliteLocalRepository::open_in_data_root(root.path())
        .expect("reopen the same persistent data root");
    let materials = reopened
        .list_materials(Some("Persistence MDF 3mm"))
        .expect("read materials after reopen");
    assert_eq!(materials.len(), 1);
    assert_eq!(materials[0].id, created.id);
    assert_eq!(materials[0].stock_quantity_milli, 3500);
    assert_eq!(materials[0].default_unit_cost_rial, 925_000);

    let conn = Connection::open(&db_path).expect("open persisted database for ledger check");
    let movement: (i64, i64, String, String) = conn
        .query_row(
            "SELECT quantity_delta_milli, unit_cost_rial, movement_type, reference_type
             FROM inventory_movements
             WHERE material_id = ?1",
            [&created.id],
            |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?, row.get(3)?)),
        )
        .expect("opening stock ledger row must survive reopen");
    assert_eq!(
        movement,
        (3500, 925_000, "purchase".to_string(), "opening_stock".to_string())
    );

    let movement_count: i64 = conn
        .query_row(
            "SELECT COUNT(*) FROM inventory_movements WHERE material_id = ?1",
            [&created.id],
            |row| row.get(0),
        )
        .expect("count persisted inventory movements");
    assert_eq!(movement_count, 1, "reopen must not duplicate opening stock");

    conn.close().expect("close ledger verification connection");
    reopened.close().expect("close reopened repository");
}
