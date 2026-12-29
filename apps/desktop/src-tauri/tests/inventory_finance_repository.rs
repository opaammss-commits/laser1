use lasercalc_desktop::repository::{AppRepository,InventoryFinanceRepository,MaterialInput,InventoryMovementInput,PricingRateInput,FinancialTransactionInput,SqliteLocalRepository,RepoError};
use std::{fs,path::PathBuf,sync::atomic::{AtomicU64,Ordering},time::{SystemTime,UNIX_EPOCH}};
static N:AtomicU64=AtomicU64::new(0);
struct Root(PathBuf);
impl Root{fn new()->Self{let p=std::env::temp_dir().join(format!("lc-inventory-{}-{}",N.fetch_add(1,Ordering::Relaxed),SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos()));fs::create_dir_all(&p).unwrap();Self(p)}}
impl Drop for Root{fn drop(&mut self){let _=fs::remove_dir_all(&self.0);}}
fn material()->MaterialInput{MaterialInput{name:"MDF 3mm".into(),material_type:"MDF".into(),thickness_microns:Some(3000),stock_unit:"sheet".into(),unit_cost_rial:Some(500000),entry_currency:"IRT".into(),low_stock_milli:Some(2000)}}
#[test] fn inventory_movements_track_stock_and_prevent_negative_stock(){
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let m=repo.create_material(material()).unwrap();assert_eq!(m.stock_milli,0);
 let add=repo.record_inventory_movement(InventoryMovementInput{material_id:m.id.clone(),movement_type:"receipt".into(),quantity_delta_milli:5000,unit_cost_rial:Some(500000),order_item_id:None,reference:None,notes:None}).unwrap();
 assert_eq!(add.quantity_delta_milli,5000);
 let used=repo.record_inventory_movement(InventoryMovementInput{material_id:m.id.clone(),movement_type:"consumption".into(),quantity_delta_milli:-1500,unit_cost_rial:None,order_item_id:None,reference:None,notes:None}).unwrap();
 assert_eq!(used.quantity_delta_milli,-1500);
 assert!(matches!(repo.record_inventory_movement(InventoryMovementInput{material_id:m.id.clone(),movement_type:"consumption".into(),quantity_delta_milli:-4000,unit_cost_rial:None,order_item_id:None,reference:None,notes:None}),Err(RepoError::Validation(_))));
 assert_eq!(repo.list_materials().unwrap()[0].stock_milli,3500);
 assert_eq!(repo.list_inventory_movements(&m.id).unwrap().len(),2);
 repo.close().unwrap();
}
#[test] fn manual_rates_upsert_and_financial_totals_are_integer_and_consistent(){
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let rate=repo.set_pricing_rate(PricingRateInput{operation_kind:"cutting".into(),rate_rial:Some(120000),entry_currency:"IRT".into(),is_enabled:true}).unwrap();
 let updated=repo.set_pricing_rate(PricingRateInput{operation_kind:"cutting".into(),rate_rial:Some(150000),entry_currency:"IRT".into(),is_enabled:true}).unwrap();
 assert_eq!(rate.id,updated.id);assert_eq!(updated.rate_rial,Some(150000));
 repo.record_financial_transaction(FinancialTransactionInput{kind:"income".into(),amount_rial:1000000,entry_currency:"IRT".into(),category:"sale".into(),description:None,order_id:None,occurred_at:None}).unwrap();
 repo.record_financial_transaction(FinancialTransactionInput{kind:"expense".into(),amount_rial:250000,entry_currency:"IRT".into(),category:"material".into(),description:None,order_id:None,occurred_at:None}).unwrap();
 repo.record_financial_transaction(FinancialTransactionInput{kind:"refund".into(),amount_rial:50000,entry_currency:"IRT".into(),category:"refund".into(),description:None,order_id:None,occurred_at:None}).unwrap();
 let summary=repo.financial_summary().unwrap();assert_eq!(summary.income_rial,1000000);assert_eq!(summary.expense_rial,250000);assert_eq!(summary.refund_rial,50000);assert_eq!(summary.net_rial,700000);
 assert_eq!(repo.list_pricing_rates().unwrap().len(),1);assert_eq!(repo.list_financial_transactions().unwrap().len(),3);
 repo.close().unwrap();
}
#[test] fn material_and_transaction_inputs_are_validated(){
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let mut m=material();m.unit_cost_rial=Some(-1);assert!(matches!(repo.create_material(m),Err(RepoError::Validation(_))));
 let bad=FinancialTransactionInput{kind:"salary".into(),amount_rial:1,entry_currency:"IRT".into(),category:"x".into(),description:None,order_id:None,occurred_at:None};
 assert!(matches!(repo.record_financial_transaction(bad),Err(RepoError::Validation(_))));
 repo.close().unwrap();
}
