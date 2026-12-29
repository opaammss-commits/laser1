use lasercalc_desktop::repository::{AppRepository,InventoryFinanceRepository,ManagementRepository,CustomerInput,ProductInput,OrderInput,OrderItemInput,MaterialInput,InventoryMovementInput,PricingRateInput,FinancialTransactionInput,OrderCostInput,ManualPriceInput,ReportDateRange,SqliteLocalRepository,RepoError};
use std::{fs,path::PathBuf,sync::atomic::{AtomicU64,Ordering},time::{SystemTime,UNIX_EPOCH}};
static N:AtomicU64=AtomicU64::new(0);
struct Root(PathBuf);
impl Root{fn new()->Self{let p=std::env::temp_dir().join(format!("lc-inventory-{}-{}",N.fetch_add(1,Ordering::Relaxed),SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos()));fs::create_dir_all(&p).unwrap();Self(p)}}
impl Drop for Root{fn drop(&mut self){let _=fs::remove_dir_all(&self.0);}}
fn material()->MaterialInput{MaterialInput{name:"MDF 3mm".into(),material_type:"MDF".into(),thickness_microns:Some(3000),stock_unit:"sheet".into(),unit_cost_rial:Some(500000),entry_currency:"IRT".into(),low_stock_milli:Some(2000)}}
#[test] fn inventory_movements_track_stock_and_prevent_negative_stock(){
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let m=repo.create_material(material()).unwrap();assert_eq!(m.stock_milli,0);assert!(m.is_low_stock);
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
 let estimate=repo.calculate_manual_price(ManualPriceInput{cutting_length_mm:2000,engraving_time_ms:0,material_cost_rial:5000,additional_cost_rial:1000,markup_basis_points:1000}).unwrap();
 assert_eq!(estimate.cutting_cost_rial,300000);assert_eq!(estimate.direct_cost_rial,306000);assert_eq!(estimate.markup_rial,30600);assert_eq!(estimate.suggested_price_rial,336600);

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
 let bad_date=FinancialTransactionInput{kind:"income".into(),amount_rial:1,entry_currency:"IRT".into(),category:"x".into(),description:None,order_id:None,occurred_at:Some("2026-02-30T12:00:00Z".into())};
 assert!(matches!(repo.record_financial_transaction(bad_date),Err(RepoError::Validation(_))));
 repo.close().unwrap();
}

#[test] fn material_update_order_costs_customer_balances_and_profit_report_work(){
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let mut m=material();m.low_stock_milli=Some(1000);let mat=repo.create_material(m.clone()).unwrap();
 m.name="MDF updated".into();let updated=repo.update_material(&mat.id,m).unwrap();assert_eq!(updated.name,"MDF updated");
 let customer=repo.create_customer(CustomerInput{name:"Balance Customer".into(),phone:None,email:None,address:None,notes:None}).unwrap();
 let order=repo.create_order(OrderInput{order_number:"PROFIT-01".into(),customer_id:Some(customer.id.clone()),status:"confirmed".into(),notes:None,items:vec![OrderItemInput{product_id:None,description:"Laser job".into(),quantity_milli:1000,unit_price_rial:100000,material_cost_rial:Some(20000),cutting_length_mm:Some(1000),engraving_time_ms:None,cutting_rate_rial_per_meter:Some(5000),engraving_rate_rial_per_minute:None,additional_cost_rial:5000}]}).unwrap();
 repo.create_order_cost(OrderCostInput{order_id:order.id.clone(),order_item_id:Some(order.items[0].id.clone()),material_id:Some(mat.id.clone()),cost_type:"labor".into(),description:"Workshop labor".into(),amount_rial:10000}).unwrap();
 for (number,status) in [("DRAFT-01","draft"),("QUOTE-01","quoted")] {
  repo.create_order(OrderInput{order_number:number.into(),customer_id:Some(customer.id.clone()),status:status.into(),notes:None,items:vec![OrderItemInput{product_id:None,description:"Unconfirmed job".into(),quantity_milli:1000,unit_price_rial:900000,material_cost_rial:None,cutting_length_mm:None,engraving_time_ms:None,cutting_rate_rial_per_meter:None,engraving_rate_rial_per_minute:None,additional_cost_rial:0}]}).unwrap();
 }
 let balances=repo.customer_balances().unwrap();assert_eq!(balances[0].balance_rial,100000);
 let report=repo.profit_loss_report().unwrap();assert_eq!(report.sales_rial,100000);assert_eq!(report.order_costs_rial,40000);assert_eq!(report.gross_profit_rial,60000);
 assert_eq!(repo.list_order_costs(&order.id).unwrap().len(),1);
 repo.close().unwrap();
}

#[test]
fn financial_reports_filter_inclusive_start_and_exclusive_end_utc_periods(){
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 for (kind,amount,date) in [
  ("income",1_000_000,"2026-01-01T00:00:00Z"),
  ("expense",200_000,"2026-01-31T23:59:59Z"),
  ("expense",300_000,"2026-02-01T00:00:00Z"),
  ("refund",50_000,"2026-01-31T12:00:00Z"),
  ("refund",25_000,"2025-12-31T23:59:59Z"),
 ] {
  repo.record_financial_transaction(FinancialTransactionInput{kind:kind.into(),amount_rial:amount,entry_currency:"IRT".into(),category:"period-test".into(),description:None,order_id:None,occurred_at:Some(date.into())}).unwrap();
 }
 let range=ReportDateRange{from_utc:Some("2026-01-01T00:00:00Z".into()),to_utc:Some("2026-02-01T00:00:00Z".into())};
 let summary=repo.financial_summary_for_period(range.clone()).unwrap();
 assert_eq!(summary.income_rial,1_000_000);
 assert_eq!(summary.expense_rial,200_000);
 assert_eq!(summary.refund_rial,50_000);
 assert_eq!(summary.net_rial,750_000);
 let report=repo.profit_loss_report_for_period(range).unwrap();
 assert_eq!(report.other_expenses_rial,200_000);
 assert_eq!(report.cash_net_rial,750_000);
 assert!(matches!(repo.financial_summary_for_period(ReportDateRange{from_utc:Some("2026-02-01T00:00:00Z".into()),to_utc:Some("2026-01-01T00:00:00Z".into())}),Err(RepoError::Validation(_))));
 assert!(matches!(repo.financial_summary_for_period(ReportDateRange{from_utc:Some("2026-02-30T00:00:00Z".into()),to_utc:None}),Err(RepoError::Validation(_))));
 repo.close().unwrap();
}


#[test]
fn profit_loss_cash_net_includes_manual_income_without_double_counting_payment_ledger() {
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 repo.record_financial_transaction(FinancialTransactionInput{kind:"income".into(),amount_rial:75000,entry_currency:"IRT".into(),category:"other-income".into(),description:None,order_id:None,occurred_at:Some("2026-03-01T10:00:00Z".into())}).unwrap();
 let report=repo.profit_loss_report().unwrap();
 assert_eq!(report.cash_net_rial,75000);
 repo.close().unwrap();
}


#[test]
fn inventory_movement_rejects_order_items_for_a_different_material() {
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let material_a=repo.create_material(material()).unwrap();
 let mut other=material();other.name="Plywood 3mm".into();
 let material_b=repo.create_material(other).unwrap();
 repo.record_inventory_movement(InventoryMovementInput{
  material_id:material_a.id.clone(),movement_type:"receipt".into(),quantity_delta_milli:1000,
  unit_cost_rial:None,order_item_id:None,reference:None,notes:None
 }).unwrap();
 let product=repo.create_product(ProductInput{
  sku:None,name:"MDF panel".into(),description:None,specifications_json:"{}".into(),
  material_id:Some(material_a.id.clone()),material_quantity_milli:Some(1000),
  base_price_rial:Some(10000),entry_currency:"IRT".into()
 }).unwrap();
 let order=repo.create_order(OrderInput{
  order_number:"MATERIAL-LINK-01".into(),customer_id:None,status:"confirmed".into(),notes:None,
  items:vec![OrderItemInput{
   product_id:Some(product.id),description:"MDF panel".into(),quantity_milli:1000,
   unit_price_rial:10000,material_cost_rial:None,cutting_length_mm:None,engraving_time_ms:None,
   cutting_rate_rial_per_meter:None,engraving_rate_rial_per_minute:None,additional_cost_rial:0
  }]
 }).unwrap();
 let item_id=order.items[0].id.clone();
 let wrong=repo.record_inventory_movement(InventoryMovementInput{
  material_id:material_b.id,movement_type:"consumption".into(),quantity_delta_milli:-1,
  unit_cost_rial:None,order_item_id:Some(item_id.clone()),reference:None,notes:None
 });
 assert!(matches!(wrong,Err(RepoError::Validation(_))));
 let right=repo.record_inventory_movement(InventoryMovementInput{
  material_id:material_a.id,movement_type:"consumption".into(),quantity_delta_milli:-1,
  unit_cost_rial:None,order_item_id:Some(item_id),reference:None,notes:None
 });
 assert!(right.is_ok());
 repo.close().unwrap();
}