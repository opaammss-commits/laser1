use lasercalc_desktop::repository::{
    AppRepository, NewOrder, NewOrderItem, NewPayment, NewRefund, SqliteLocalRepository,
};
use std::path::{Path, PathBuf};

struct TempRoot(PathBuf);
impl TempRoot {
    fn new() -> Self {
        let path = std::env::temp_dir().join(format!("lasercalc-refund-{}", uuid::Uuid::now_v7()));
        std::fs::create_dir_all(&path).expect("create temp data root");
        Self(path)
    }
    fn path(&self) -> &Path { &self.0 }
}
impl Drop for TempRoot {
    fn drop(&mut self) { let _ = std::fs::remove_dir_all(&self.0); }
}

#[test]
fn refunds_reduce_net_paid_balance_and_profit_and_cannot_exceed_receipts() {
    let root = TempRoot::new();
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open repository");
    let order = repo.create_order(&NewOrder {
        customer_id: None,
        items: vec![NewOrderItem {
            description: "Refundable test order".into(),
            quantity_milli: 1000,
            unit_price_rial: 10000,
            materials: vec![],
        }],
        discount_rial: 0,
        tax_rial: 0,
        notes: None,
    }).expect("create order");

    let paid = repo.record_order_payment(&NewPayment {
        order_id: order.id.clone(),
        amount_rial: 5000,
        payment_method: "cash".into(),
        reference: None,
        note: Some("deposit".into()),
        paid_at: None,
    }).expect("record receipt");
    assert_eq!(paid.paid_rial, 5000);
    assert_eq!(paid.balance_rial, 5000);

    let after_refund = repo.record_order_refund(&NewRefund {
        order_id: order.id.clone(),
        amount_rial: 2000,
        payment_method: "cash".into(),
        note: Some("partial refund".into()),
        paid_at: None,
    }).expect("record partial refund");
    assert_eq!(after_refund.paid_rial, 3000);
    assert_eq!(after_refund.balance_rial, 7000);

    let summary = repo.get_financial_summary().expect("financial summary");
    assert_eq!(summary.customer_receipts_rial, 5000);
    assert_eq!(summary.cash_outflows_rial, 2000);
    assert_eq!(summary.refunds_rial, 2000);
    assert_eq!(summary.net_profit_rial, -2000);
    assert_eq!(summary.outstanding_order_balance_rial, 7000);

    assert!(repo.record_order_refund(&NewRefund {
        order_id: order.id.clone(),
        amount_rial: 4000,
        payment_method: "cash".into(),
        note: None,
        paid_at: None,
    }).is_err());

    let final_refund = repo.record_order_refund(&NewRefund {
        order_id: order.id.clone(),
        amount_rial: 3000,
        payment_method: "cash".into(),
        note: None,
        paid_at: None,
    }).expect("refund remaining paid balance");
    assert_eq!(final_refund.paid_rial, 0);
    assert_eq!(final_refund.balance_rial, 10000);
    repo.close().expect("close repository");
}
