use lasercalc_desktop::repository::{
    AppRepository, NewCashInflow, NewOrder, NewOrderCost, NewOrderItem, NewPayment, NewRefund, SqliteLocalRepository,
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


#[test]
fn order_costs_and_standalone_income_are_persisted_and_included_in_profit() {
    let root = TempRoot::new();
    let repo = SqliteLocalRepository::open_in_data_root(root.path()).expect("open repository");
    let order = repo.create_order(&NewOrder {
        customer_id: None,
        items: vec![NewOrderItem {
            description: "Costed laser order".into(),
            quantity_milli: 1000,
            unit_price_rial: 10000,
            materials: vec![],
        }],
        discount_rial: 0,
        tax_rial: 0,
        notes: None,
    }).expect("create order");

    let costs = vec![
        NewOrderCost {
            order_id: order.id.clone(),
            cost_type: "cutting".into(),
            description: "Laser service".into(),
            amount_rial: 1500,
        },
        NewOrderCost {
            order_id: order.id.clone(),
            cost_type: "other".into(),
            description: "Packaging".into(),
            amount_rial: 500,
        },
    ];
    let saved = repo.replace_order_costs(&order.id, &costs).expect("save draft costs");
    assert_eq!(saved.iter().map(|cost| cost.amount_rial).sum::<i64>(), 2000);

    repo.update_order_status(&order.id, "confirmed").expect("confirm order");
    repo.update_order_status(&order.id, "in_progress").expect("start production");
    repo.update_order_status(&order.id, "completed").expect("complete order");

    repo.record_order_payment(&NewPayment {
        order_id: order.id.clone(),
        amount_rial: 10000,
        payment_method: "cash".into(),
        reference: None,
        note: Some("full receipt".into()),
        paid_at: None,
    }).expect("record order receipt");

    assert!(repo.replace_order_costs(&order.id, &[]).is_err(),
        "cost snapshots must be immutable after payment history exists");

    repo.record_cash_inflow(&NewCashInflow {
        amount_rial: 2500,
        payment_method: "card".into(),
        category: "other_income".into(),
        reference: None,
        note: Some("Independent workshop income".into()),
        paid_at: None,
    }).expect("record standalone income");
    let inflows = repo.list_cash_inflows().expect("list standalone income");
    assert_eq!(inflows.len(), 1);
    assert_eq!(inflows[0].order_id, None);
    assert_eq!(inflows[0].direction, "in");

    let summary = repo.get_financial_summary().expect("financial summary");
    assert_eq!(summary.completed_revenue_rial, 10000);
    assert_eq!(summary.order_cost_rial, 2000);
    assert_eq!(summary.gross_profit_rial, 8000);
    assert_eq!(summary.standalone_income_rial, 2500);
    assert_eq!(summary.net_profit_rial, 10500);
    repo.close().expect("close repository");
}
