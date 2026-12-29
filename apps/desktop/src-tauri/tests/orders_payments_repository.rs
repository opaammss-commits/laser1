use lasercalc_desktop::repository::{AppRepository,CustomerInput,ManagementRepository,OrderInput,OrderItemInput,PaymentInput,ProductInput,SqliteLocalRepository,RepoError,InventoryFinanceRepository};
use std::{fs,path::PathBuf,sync::atomic::{AtomicU64,Ordering},time::{SystemTime,UNIX_EPOCH}};
static N:AtomicU64=AtomicU64::new(0);struct Root(PathBuf);
impl Root{fn new()->Self{let p=std::env::temp_dir().join(format!("lc-orders-{}-{}",N.fetch_add(1,Ordering::Relaxed),SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos()));fs::create_dir_all(&p).unwrap();Self(p)}}
impl Drop for Root{fn drop(&mut self){let _=fs::remove_dir_all(&self.0);}}
#[test] fn orders_snapshot_prices_and_payments_write_one_financial_ledger_entry(){
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let c=repo.create_customer(CustomerInput{name:"Customer".into(),phone:None,email:None,address:None,notes:None}).unwrap();
 let p=repo.create_product(ProductInput{sku:None,name:"Product".into(),description:None,specifications_json:"{}".into(),material_id:None,material_quantity_milli:None,base_price_rial:Some(50000),entry_currency:"IRT".into()}).unwrap();
 let order=repo.create_order(OrderInput{order_number:"ORD-001".into(),customer_id:Some(c.id),status:"draft".into(),notes:None,items:vec![OrderItemInput{product_id:Some(p.id),description:"Snapshot title".into(),quantity_milli:2000,unit_price_rial:100000,material_cost_rial:Some(20000),cutting_length_mm:Some(1200),engraving_time_ms:None,cutting_rate_rial_per_meter:Some(5000),engraving_rate_rial_per_minute:None,additional_cost_rial:0}]}).unwrap();
 assert_eq!(order.total_rial,200000);assert_eq!(order.balance_rial,200000);assert_eq!(order.items[0].description_snapshot,"Snapshot title");
 let receipt=repo.record_payment(PaymentInput{order_id:order.id.clone(),direction:"receipt".into(),amount_rial:100000,entry_currency:"IRT".into(),method:Some("cash".into()),reference:None,related_payment_id:None,paid_at:None}).unwrap();
 let refund=repo.record_payment(PaymentInput{order_id:order.id.clone(),direction:"refund".into(),amount_rial:25000,entry_currency:"IRT".into(),method:None,reference:None,related_payment_id:Some(receipt.id),paid_at:None}).unwrap();
 assert_eq!(refund.direction,"refund");
 let updated=repo.get_order(&order.id).unwrap().unwrap();assert_eq!(updated.paid_rial,75000);assert_eq!(updated.balance_rial,125000);
 assert!(matches!(repo.update_order(&order.id,OrderInput{order_number:"ORD-001".into(),customer_id:None,status:"draft".into(),notes:None,items:vec![OrderItemInput{product_id:None,description:"changed".into(),quantity_milli:1000,unit_price_rial:1,material_cost_rial:None,cutting_length_mm:None,engraving_time_ms:None,cutting_rate_rial_per_meter:None,engraving_rate_rial_per_minute:None,additional_cost_rial:0}]}),Err(RepoError::Validation(_))));
 repo.close().unwrap();
}
#[test] fn refund_cannot_exceed_receipt_or_cross_orders(){
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let make=|n:&str|OrderInput{order_number:n.into(),customer_id:None,status:"draft".into(),notes:None,items:vec![OrderItemInput{product_id:None,description:"Work".into(),quantity_milli:1000,unit_price_rial:1000,material_cost_rial:None,cutting_length_mm:None,engraving_time_ms:None,cutting_rate_rial_per_meter:None,engraving_rate_rial_per_minute:None,additional_cost_rial:0}]};
 let a=repo.create_order(make("A")).unwrap();let b=repo.create_order(make("B")).unwrap();
 let receipt=repo.record_payment(PaymentInput{order_id:a.id.clone(),direction:"receipt".into(),amount_rial:100,entry_currency:"IRT".into(),method:None,reference:None,related_payment_id:None,paid_at:None}).unwrap();
 let bad=PaymentInput{order_id:a.id.clone(),direction:"refund".into(),amount_rial:101,entry_currency:"IRT".into(),method:None,reference:None,related_payment_id:Some(receipt.id.clone()),paid_at:None};
 assert!(matches!(repo.record_payment(bad),Err(RepoError::Validation(_))));
 let cross=PaymentInput{order_id:b.id,direction:"refund".into(),amount_rial:1,entry_currency:"IRT".into(),method:None,reference:None,related_payment_id:Some(receipt.id),paid_at:None};
 assert!(matches!(repo.record_payment(cross),Err(RepoError::Validation(_))));
 repo.close().unwrap();
}


#[test]
fn paid_order_cannot_be_cancelled_until_all_receipts_are_refunded() {
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let customer=repo.create_customer(CustomerInput{name:"Settlement customer".into(),phone:None,email:None,address:None,notes:None}).unwrap();
 let order=repo.create_order(OrderInput{
  order_number:"SETTLE-001".into(),customer_id:Some(customer.id.clone()),status:"confirmed".into(),notes:None,
  items:vec![OrderItemInput{product_id:None,description:"Custom work".into(),quantity_milli:1000,unit_price_rial:5000,material_cost_rial:None,cutting_length_mm:None,engraving_time_ms:None,cutting_rate_rial_per_meter:None,engraving_rate_rial_per_minute:None,additional_cost_rial:0}]
 }).unwrap();
 let receipt=repo.record_payment(PaymentInput{order_id:order.id.clone(),direction:"receipt".into(),amount_rial:2000,entry_currency:"IRR".into(),method:None,reference:None,related_payment_id:None,paid_at:None}).unwrap();
 assert!(matches!(repo.transition_order_status(&order.id,"cancelled".into()),Err(RepoError::Validation(_))));
 let refund=repo.record_payment(PaymentInput{order_id:order.id.clone(),direction:"refund".into(),amount_rial:2000,entry_currency:"IRR".into(),method:None,reference:None,related_payment_id:Some(receipt.id),paid_at:None}).unwrap();
 assert_eq!(refund.direction,"refund");
 let cancelled=repo.transition_order_status(&order.id,"cancelled".into()).unwrap();
 assert_eq!(cancelled.status,"cancelled");
 let balances=repo.customer_balances().unwrap();
 assert_eq!(balances.iter().find(|b|b.customer_id==customer.id).unwrap().balance_rial,0);
 repo.close().unwrap();
}


#[test]
fn cancelled_order_rejects_new_receipts_and_refunds() {
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let order=repo.create_order(OrderInput{
  order_number:"CANCELLED-PAYMENT-01".into(),customer_id:None,status:"confirmed".into(),notes:None,
  items:vec![OrderItemInput{product_id:None,description:"Cancelled work".into(),quantity_milli:1000,unit_price_rial:5000,material_cost_rial:None,cutting_length_mm:None,engraving_time_ms:None,cutting_rate_rial_per_meter:None,engraving_rate_rial_per_minute:None,additional_cost_rial:0}]
 }).unwrap();
 repo.transition_order_status(&order.id,"cancelled".into()).unwrap();
 let receipt=PaymentInput{order_id:order.id.clone(),direction:"receipt".into(),amount_rial:1000,entry_currency:"IRR".into(),method:None,reference:None,related_payment_id:None,paid_at:None};
 assert!(matches!(repo.record_payment(receipt),Err(RepoError::Validation(_))));
 assert!(repo.list_payments(&order.id).unwrap().is_empty());
 repo.close().unwrap();
}


#[test]
fn customer_with_open_balance_cannot_be_archived_or_disappear_from_balance_report() {
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let customer=repo.create_customer(CustomerInput{name:"Open balance".into(),phone:None,email:None,address:None,notes:None}).unwrap();
 let order=repo.create_order(OrderInput{
  order_number:"ARCHIVE-CUSTOMER-OPEN".into(),customer_id:Some(customer.id.clone()),status:"confirmed".into(),notes:None,
  items:vec![OrderItemInput{product_id:None,description:"Unpaid order".into(),quantity_milli:1000,unit_price_rial:9000,material_cost_rial:None,cutting_length_mm:None,engraving_time_ms:None,cutting_rate_rial_per_meter:None,engraving_rate_rial_per_minute:None,additional_cost_rial:0}]
 }).unwrap();
 assert!(matches!(repo.archive_customer(&customer.id),Err(RepoError::Validation(_))));
 assert!(repo.get_customer(&customer.id).unwrap().unwrap().archived_at.is_none());
 let balances=repo.customer_balances().unwrap();
 assert_eq!(balances.iter().find(|b|b.customer_id==customer.id).unwrap().balance_rial,9000);
 assert_eq!(repo.get_order(&order.id).unwrap().unwrap().total_rial,9000);
 repo.close().unwrap();
}

#[test]
fn active_unpaid_order_cannot_be_archived_out_of_sales_and_profit_reports() {
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let order=repo.create_order(OrderInput{
  order_number:"ARCHIVE-ACTIVE-UNPAID".into(),customer_id:None,status:"confirmed".into(),notes:None,
  items:vec![OrderItemInput{product_id:None,description:"Confirmed sale".into(),quantity_milli:1000,unit_price_rial:12000,material_cost_rial:None,cutting_length_mm:None,engraving_time_ms:None,cutting_rate_rial_per_meter:None,engraving_rate_rial_per_minute:None,additional_cost_rial:0}]
 }).unwrap();
 assert!(matches!(repo.archive_order(&order.id),Err(RepoError::Validation(_))));
 assert!(repo.get_order(&order.id).unwrap().unwrap().archived_at.is_none());
 assert_eq!(repo.profit_loss_report().unwrap().sales_rial,12000);
 repo.archive_order("missing-order").unwrap_err();
 repo.close().unwrap();
}

#[test]
fn draft_and_cancelled_unpaid_orders_can_be_archived() {
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 for (number,status) in [("ARCHIVE-DRAFT","draft"),("ARCHIVE-CANCELLED","cancelled")] {
  let order=repo.create_order(OrderInput{order_number:number.into(),customer_id:None,status:status.into(),notes:None,
   items:vec![OrderItemInput{product_id:None,description:"Non-sale".into(),quantity_milli:1000,unit_price_rial:1000,material_cost_rial:None,cutting_length_mm:None,engraving_time_ms:None,cutting_rate_rial_per_meter:None,engraving_rate_rial_per_minute:None,additional_cost_rial:0}]}).unwrap();
  repo.archive_order(&order.id).unwrap();
 }
 repo.close().unwrap();
}


#[test]
fn draft_order_with_linked_cost_cannot_be_archived_out_of_cost_reports() {
 let root=Root::new();let repo=SqliteLocalRepository::open_in_data_root(&root.0).unwrap();
 let order=repo.create_order(OrderInput{order_number:"ARCHIVE-LINKED-COST".into(),customer_id:None,status:"draft".into(),notes:None,
  items:vec![OrderItemInput{product_id:None,description:"Draft job".into(),quantity_milli:1000,unit_price_rial:1000,material_cost_rial:None,cutting_length_mm:None,engraving_time_ms:None,cutting_rate_rial_per_meter:None,engraving_rate_rial_per_minute:None,additional_cost_rial:0}]}).unwrap();
 repo.create_order_cost(lasercalc_desktop::repository::OrderCostInput{order_id:order.id.clone(),order_item_id:Some(order.items[0].id.clone()),material_id:None,cost_type:"labor".into(),description:"Recorded labor".into(),amount_rial:500}).unwrap();
 assert!(matches!(repo.archive_order(&order.id),Err(RepoError::Validation(_))));
 assert!(repo.get_order(&order.id).unwrap().unwrap().archived_at.is_none());
 repo.close().unwrap();
}
