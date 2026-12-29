//! Customer and product CRUD integration tests against persistent SQLite.
use lasercalc_desktop::config::DataDirectories;
use lasercalc_desktop::repository::{
    AppRepository, CustomerInput, ManagementRepository, ProductInput, RepoError,
    SqliteLocalRepository,
};
use std::fs;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

static COUNTER: AtomicU64 = AtomicU64::new(0);

struct TempRoot(PathBuf);
impl TempRoot {
    fn new() -> Self {
        let n=COUNTER.fetch_add(1,Ordering::Relaxed);
        let stamp=SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos();
        let path=std::env::temp_dir().join(format!("lasercalc-management-{n}-{stamp}"));
        fs::create_dir_all(&path).expect("create temp root");
        Self(path)
    }
    fn path(&self)->&std::path::Path { &self.0 }
}
impl Drop for TempRoot { fn drop(&mut self){let _=fs::remove_dir_all(&self.0);} }

fn customer(name:&str)->CustomerInput {
    CustomerInput{name:name.into(),phone:Some("09120000000".into()),email:Some("test@example.com".into()),address:None,notes:Some("initial".into())}
}
fn product(name:&str)->ProductInput {
    ProductInput{sku:Some("SKU-001".into()),name:name.into(),description:Some("description".into()),specifications_json:"{\"width_mm\":100}".into(),material_id:None,material_quantity_milli:Some(1500),base_price_rial:Some(125000),entry_currency:"IRT".into()}
}

#[test]
fn customer_crud_archive_and_persistence_work() {
    let root=TempRoot::new();
    let repo=SqliteLocalRepository::open_in_data_root(root.path()).expect("open database");
    let created=repo.create_customer(customer("  مشتری اول  ")).expect("create customer");
    assert_eq!(created.name,"مشتری اول");
    assert_eq!(created.phone.as_deref(),Some("09120000000"));
    assert!(created.archived_at.is_none());

    let mut changed=customer("مشتری ویرایش‌شده");
    changed.notes=Some("updated".into());
    let updated=repo.update_customer(&created.id,changed).expect("update customer");
    assert_eq!(updated.id,created.id);
    assert_eq!(updated.created_at,created.created_at);
    assert_eq!(updated.notes.as_deref(),Some("updated"));
    assert_eq!(repo.get_customer(&created.id).unwrap(),Some(updated.clone()));
    assert_eq!(repo.list_customers(false).unwrap().len(),1);

    repo.archive_customer(&created.id).expect("archive customer");
    assert!(repo.get_customer(&created.id).unwrap().unwrap().archived_at.is_some());
    assert!(repo.list_customers(false).unwrap().is_empty());
    assert_eq!(repo.list_customers(true).unwrap().len(),1);
    assert!(matches!(repo.archive_customer(&created.id),Err(RepoError::NotFound(_))));

    let db=repo.db_path().to_path_buf();
    repo.close().expect("close database");
    let reopened=SqliteLocalRepository::open_at_path(&db,root.path()).expect("reopen database");
    assert_eq!(reopened.get_customer(&created.id).unwrap().unwrap().name,"مشتری ویرایش‌شده");
    reopened.close().expect("close reopened database");
}

#[test]
fn customer_validation_rejects_invalid_input_without_writing() {
    let root=TempRoot::new();
    let repo=SqliteLocalRepository::open_in_data_root(root.path()).expect("open database");
    let mut invalid=customer(" ");
    assert!(matches!(repo.create_customer(invalid.clone()),Err(RepoError::Validation(_))));
    invalid=customer("Valid");
    invalid.email=Some("not-an-email".into());
    assert!(matches!(repo.create_customer(invalid),Err(RepoError::Validation(_))));
    assert!(repo.list_customers(true).unwrap().is_empty());
    repo.close().unwrap();
}

#[test]
fn product_crud_preserves_history_and_validates_specs_and_foreign_keys() {
    let root=TempRoot::new();
    let repo=SqliteLocalRepository::open_in_data_root(root.path()).expect("open database");
    let created=repo.create_product(product("محصول اول")).expect("create product");
    assert_eq!(created.base_price_rial,Some(125000));
    assert_eq!(created.material_quantity_milli,Some(1500));

    let mut changed=product("محصول اصلاح‌شده");
    changed.sku=Some("SKU-002".into());
    changed.base_price_rial=Some(150001);
    let updated=repo.update_product(&created.id,changed).expect("update product");
    assert_eq!(updated.id,created.id);
    assert_eq!(updated.created_at,created.created_at);
    assert_eq!(updated.base_price_rial,Some(150001));
    assert_eq!(repo.list_products(false).unwrap().len(),1);

    let mut bad_json=product("Bad JSON");
    bad_json.sku=Some("SKU-BAD".into());
    bad_json.specifications_json="[1,2]".into();
    assert!(matches!(repo.create_product(bad_json),Err(RepoError::Validation(_))));

    let mut bad_fk=product("Bad material");
    bad_fk.sku=Some("SKU-FK".into());
    bad_fk.material_id=Some("missing-material".into());
    assert!(repo.create_product(bad_fk).is_err());

    repo.archive_product(&created.id).expect("archive product");
    assert!(repo.list_products(false).unwrap().is_empty());
    assert_eq!(repo.list_products(true).unwrap().len(),1);
    repo.close().unwrap();
}

#[test]
fn duplicate_sku_and_invalid_price_are_rejected() {
    let root=TempRoot::new();
    let repo=SqliteLocalRepository::open_in_data_root(root.path()).expect("open database");
    repo.create_product(product("Product A")).expect("create first product");
    assert!(repo.create_product(product("Product B")).is_err());
    let mut invalid=product("Product C");
    invalid.sku=Some("SKU-003".into());
    invalid.base_price_rial=Some(-1);
    assert!(matches!(repo.create_product(invalid),Err(RepoError::Validation(_))));
    repo.close().unwrap();
}
