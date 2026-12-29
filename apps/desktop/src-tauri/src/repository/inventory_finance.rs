//! Inventory, manual pricing, and financial ledger operations for Workstream 3.
use super::{RepoError, SqliteLocalRepository};
use rusqlite::{params, OptionalExtension};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct MaterialInput {
    pub name: String, pub material_type: String, pub thickness_microns: Option<i64>,
    pub stock_unit: String, pub unit_cost_rial: Option<i64>, pub entry_currency: String,
    pub low_stock_milli: Option<i64>,
}
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct MaterialRecord {
    pub id: String, pub name: String, pub material_type: String, pub thickness_microns: Option<i64>,
    pub stock_unit: String, pub unit_cost_rial: Option<i64>, pub entry_currency: String,
    pub low_stock_milli: Option<i64>, pub is_active: bool, pub stock_milli: i64, pub is_low_stock: bool,
    pub created_at: String, pub updated_at: String,
}
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct InventoryMovementInput {
    pub material_id: String, pub movement_type: String, pub quantity_delta_milli: i64,
    pub unit_cost_rial: Option<i64>, pub order_item_id: Option<String>,
    pub reference: Option<String>, pub notes: Option<String>,
}
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct InventoryMovementRecord {
    pub id: String, pub material_id: String, pub movement_type: String, pub quantity_delta_milli: i64,
    pub unit_cost_rial: Option<i64>, pub order_item_id: Option<String>,
    pub reference: Option<String>, pub notes: Option<String>, pub created_at: String,
}
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct PricingRateInput { pub operation_kind: String, pub rate_rial: Option<i64>, pub entry_currency: String, pub is_enabled: bool }
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct PricingRateRecord { pub id: String, pub operation_kind: String, pub billing_unit: String, pub rate_rial: Option<i64>, pub entry_currency: String, pub is_enabled: bool, pub updated_at: String }
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct FinancialTransactionInput {
    pub kind: String, pub amount_rial: i64, pub entry_currency: String, pub category: String,
    pub description: Option<String>, pub order_id: Option<String>, pub occurred_at: Option<String>,
}
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct FinancialTransactionRecord {
    pub id: String, pub kind: String, pub amount_rial: i64, pub entry_currency: String, pub category: String,
    pub description: Option<String>, pub order_id: Option<String>, pub payment_id: Option<String>,
    pub occurred_at: String, pub created_at: String,
}


#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ManualPriceInput { pub cutting_length_mm:i64, pub engraving_time_ms:i64, pub material_cost_rial:i64, pub additional_cost_rial:i64, pub markup_basis_points:i64 }
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ManualPriceEstimate { pub cutting_cost_rial:i64, pub engraving_cost_rial:i64, pub material_cost_rial:i64, pub additional_cost_rial:i64, pub direct_cost_rial:i64, pub markup_rial:i64, pub suggested_price_rial:i64 }

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OrderCostInput { pub order_id:String, pub order_item_id:Option<String>, pub material_id:Option<String>, pub cost_type:String, pub description:String, pub amount_rial:i64 }
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OrderCostRecord { pub id:String, pub order_id:String, pub order_item_id:Option<String>, pub material_id:Option<String>, pub cost_type:String, pub description:String, pub amount_rial:i64, pub created_at:String }
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct CustomerBalanceRecord { pub customer_id:String, pub customer_name:String, pub order_total_rial:i64, pub paid_rial:i64, pub balance_rial:i64 }
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ProfitLossReport { pub sales_rial:i64, pub order_costs_rial:i64, pub other_expenses_rial:i64, pub receipts_rial:i64, pub refunds_rial:i64, pub cash_net_rial:i64, pub gross_profit_rial:i64 }

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Default)]
pub struct ReportDateRange {
    /// Inclusive UTC timestamp in YYYY-MM-DDTHH:MM:SSZ format.
    pub from_utc: Option<String>,
    /// Exclusive UTC timestamp in YYYY-MM-DDTHH:MM:SSZ format.
    pub to_utc: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct FinancialSummary {
    pub income_rial: i64, pub expense_rial: i64, pub refund_rial: i64, pub net_rial: i64,
}

pub trait InventoryFinanceRepository: Send + Sync {
    fn create_material(&self, input: MaterialInput) -> Result<MaterialRecord, RepoError>;
    fn list_materials(&self) -> Result<Vec<MaterialRecord>, RepoError>;
    fn update_material(&self,id:&str,input:MaterialInput)->Result<MaterialRecord,RepoError>;
    fn set_material_active(&self, id: &str, active: bool) -> Result<(), RepoError>;
    fn record_inventory_movement(&self, input: InventoryMovementInput) -> Result<InventoryMovementRecord, RepoError>;
    fn list_inventory_movements(&self, material_id: &str) -> Result<Vec<InventoryMovementRecord>, RepoError>;
    fn set_pricing_rate(&self, input: PricingRateInput) -> Result<PricingRateRecord, RepoError>;
    fn list_pricing_rates(&self) -> Result<Vec<PricingRateRecord>, RepoError>;
    fn record_financial_transaction(&self, input: FinancialTransactionInput) -> Result<FinancialTransactionRecord, RepoError>;
    fn list_financial_transactions(&self) -> Result<Vec<FinancialTransactionRecord>, RepoError>;
    fn financial_summary(&self) -> Result<FinancialSummary, RepoError>;
    fn financial_summary_for_period(&self, range: ReportDateRange) -> Result<FinancialSummary, RepoError>;
    fn create_order_cost(&self,input:OrderCostInput)->Result<OrderCostRecord,RepoError>;
    fn list_order_costs(&self,order_id:&str)->Result<Vec<OrderCostRecord>,RepoError>;
    fn customer_balances(&self)->Result<Vec<CustomerBalanceRecord>,RepoError>;
    fn profit_loss_report(&self)->Result<ProfitLossReport,RepoError>;
    fn profit_loss_report_for_period(&self, range: ReportDateRange) -> Result<ProfitLossReport, RepoError>;
    fn calculate_manual_price(&self,input:ManualPriceInput)->Result<ManualPriceEstimate,RepoError>;
}
impl InventoryFinanceRepository for SqliteLocalRepository {
    fn create_material(&self, mut i: MaterialInput) -> Result<MaterialRecord, RepoError> {
        i.name=clean(&i.name,160,"Material name")?; i.material_type=clean(&i.material_type,80,"Material type")?;
        i.stock_unit=clean(&i.stock_unit,24,"Stock unit")?;
        validate_currency(&i.entry_currency)?;
        if i.thickness_microns.is_some_and(|v|v<=0)||i.unit_cost_rial.is_some_and(|v|v<0)||i.low_stock_milli.is_some_and(|v|v<0){return Err(RepoError::Validation("Thickness must be positive; costs and stock thresholds cannot be negative".into()));}
        let id=Uuid::now_v7().to_string();
        self.with_connection(|c|{
            c.execute("INSERT INTO materials(id,name,material_type,thickness_microns,stock_unit,unit_cost_rial,entry_currency,low_stock_milli,created_at,updated_at) VALUES(?1,?2,?3,?4,?5,?6,?7,?8,strftime('%Y-%m-%dT%H:%M:%fZ','now'),strftime('%Y-%m-%dT%H:%M:%fZ','now'))",params![id,i.name,i.material_type,i.thickness_microns,i.stock_unit,i.unit_cost_rial,i.entry_currency,i.low_stock_milli]).map_err(|e|RepoError::Storage(format!("Create material failed: {e}")))?;
            material(c,&id)?.ok_or_else(||RepoError::Storage("Created material could not be loaded".into()))
        })
    }

    fn update_material(&self,id:&str,mut i:MaterialInput)->Result<MaterialRecord,RepoError>{
        let id=valid_id(id)?;
        i.name=clean(&i.name,160,"Material name")?;i.material_type=clean(&i.material_type,80,"Material type")?;i.stock_unit=clean(&i.stock_unit,24,"Stock unit")?;validate_currency(&i.entry_currency)?;
        if i.thickness_microns.is_some_and(|v|v<=0)||i.unit_cost_rial.is_some_and(|v|v<0)||i.low_stock_milli.is_some_and(|v|v<0){return Err(RepoError::Validation("Thickness must be positive; costs and stock thresholds cannot be negative".into()));}
        self.with_connection(|c|{let n=c.execute("UPDATE materials SET name=?2,material_type=?3,thickness_microns=?4,stock_unit=?5,unit_cost_rial=?6,entry_currency=?7,low_stock_milli=?8,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?1 AND is_active=1",params![id,i.name,i.material_type,i.thickness_microns,i.stock_unit,i.unit_cost_rial,i.entry_currency,i.low_stock_milli]).map_err(storage)?;if n==0{return Err(RepoError::NotFound("Active material not found".into()));}material(c,&id)?.ok_or_else(||RepoError::Storage("Updated material missing".into()))})
    }
    fn list_materials(&self)->Result<Vec<MaterialRecord>,RepoError>{
        self.with_connection(|c|{
            let mut s=c.prepare("SELECT id FROM materials ORDER BY is_active DESC,name COLLATE NOCASE").map_err(storage)?;
            let ids=s.query_map([],|r|r.get::<_,String>(0)).map_err(storage)?.collect::<Result<Vec<_>,_>>().map_err(storage)?;
            ids.iter().map(|id|material(c,id)?.ok_or_else(||RepoError::Storage("Material disappeared".into()))).collect()
        })
    }
    fn set_material_active(&self,id:&str,active:bool)->Result<(),RepoError>{
        let id=valid_id(id)?;
        self.with_connection(|c|{
            let n=c.execute("UPDATE materials SET is_active=?2,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?1",params![id,active]).map_err(storage)?;
            if n==0{return Err(RepoError::NotFound("Material not found".into()));} Ok(())
        })
    }
    fn record_inventory_movement(&self,mut i:InventoryMovementInput)->Result<InventoryMovementRecord,RepoError>{
        i.material_id=valid_id(&i.material_id)?;
        if !matches!(i.movement_type.as_str(),"receipt"|"consumption"|"adjustment"|"reversal")||i.quantity_delta_milli==0||i.unit_cost_rial.is_some_and(|v|v<0){return Err(RepoError::Validation("Invalid inventory movement type, quantity, or unit cost".into()));}
        if (i.movement_type=="receipt"&&i.quantity_delta_milli<0)||(i.movement_type=="consumption"&&i.quantity_delta_milli>0){return Err(RepoError::Validation("Receipt quantity must be positive and consumption quantity must be negative".into()));}
        i.order_item_id=i.order_item_id.map(|v|valid_id(&v)).transpose()?;
        i.reference=optional(i.reference,120,"Reference")?;i.notes=optional(i.notes,2000,"Notes")?;
        let id=Uuid::now_v7().to_string();
        self.with_connection(|c|{
            let tx=c.transaction().map_err(storage)?;
            let exists:i64=tx.query_row("SELECT COUNT(*) FROM materials WHERE id=?1 AND is_active=1",params![i.material_id],|r|r.get(0)).map_err(storage)?;
            if exists!=1{return Err(RepoError::NotFound("Active material not found".into()));}
            if let Some(order_item_id)=&i.order_item_id {
                let linked:i64=tx.query_row(
                    "SELECT COUNT(*) FROM order_items oi
                     JOIN orders o ON o.id=oi.order_id
                     LEFT JOIN products p ON p.id=oi.product_id
                     WHERE oi.id=?1 AND o.archived_at IS NULL
                       AND (p.material_id IS NULL OR p.material_id=?2)",
                    params![order_item_id,i.material_id],|r|r.get(0)
                ).map_err(storage)?;
                if linked!=1 {
                    return Err(RepoError::Validation("Inventory movement must reference an active order item using this material".into()));
                }
            }
            let current:i64=tx.query_row("SELECT COALESCE(SUM(quantity_delta_milli),0) FROM inventory_movements WHERE material_id=?1",params![i.material_id],|r|r.get(0)).map_err(storage)?;
            let next=current.checked_add(i.quantity_delta_milli).ok_or_else(||RepoError::Validation("Stock quantity overflow".into()))?;
            if next<0{return Err(RepoError::Validation("Insufficient stock: this movement would make stock negative".into()));}
            tx.execute("INSERT INTO inventory_movements(id,material_id,movement_type,quantity_delta_milli,unit_cost_rial,order_item_id,reference,notes,created_at) VALUES(?1,?2,?3,?4,?5,?6,?7,?8,strftime('%Y-%m-%dT%H:%M:%fZ','now'))",params![id,i.material_id,i.movement_type,i.quantity_delta_milli,i.unit_cost_rial,i.order_item_id,i.reference,i.notes]).map_err(storage)?;
            tx.commit().map_err(storage)?;
            movement(c,&id)?.ok_or_else(||RepoError::Storage("Inventory movement could not be loaded".into()))
        })
    }
    fn list_inventory_movements(&self,id:&str)->Result<Vec<InventoryMovementRecord>,RepoError>{
        let id=valid_id(id)?;
        self.with_connection(|c|{
            let mut s=c.prepare("SELECT id FROM inventory_movements WHERE material_id=?1 ORDER BY created_at DESC,id DESC").map_err(storage)?;
            let ids=s.query_map(params![id],|r|r.get::<_,String>(0)).map_err(storage)?.collect::<Result<Vec<_>,_>>().map_err(storage)?;
            ids.iter().map(|v|movement(c,v)?.ok_or_else(||RepoError::Storage("Movement disappeared".into()))).collect()
        })
    }
    fn set_pricing_rate(&self,i:PricingRateInput)->Result<PricingRateRecord,RepoError>{
        validate_currency(&i.entry_currency)?;
        if !matches!(i.operation_kind.as_str(),"cutting"|"engraving")||i.rate_rial.is_some_and(|v|v<0){return Err(RepoError::Validation("Pricing operation must be cutting or engraving; rate cannot be negative".into()));}
        let unit=if i.operation_kind=="cutting"{"per_meter"}else{"per_minute"};
        self.with_connection(|c|{
            c.execute("INSERT INTO pricing_rates(id,operation_kind,billing_unit,rate_rial,entry_currency,is_enabled,created_at,updated_at) VALUES(?1,?2,?3,?4,?5,?6,strftime('%Y-%m-%dT%H:%M:%fZ','now'),strftime('%Y-%m-%dT%H:%M:%fZ','now')) ON CONFLICT(operation_kind,billing_unit) DO UPDATE SET rate_rial=excluded.rate_rial,entry_currency=excluded.entry_currency,is_enabled=excluded.is_enabled,updated_at=excluded.updated_at",params![Uuid::now_v7().to_string(),i.operation_kind,unit,i.rate_rial,i.entry_currency,i.is_enabled]).map_err(storage)?;
            c.query_row("SELECT id,operation_kind,billing_unit,rate_rial,entry_currency,is_enabled,updated_at FROM pricing_rates WHERE operation_kind=?1 AND billing_unit=?2",params![i.operation_kind,unit],map_rate).map_err(storage)
        })
    }
    fn list_pricing_rates(&self)->Result<Vec<PricingRateRecord>,RepoError>{
        self.with_connection(|c|{
            let mut s=c.prepare("SELECT id,operation_kind,billing_unit,rate_rial,entry_currency,is_enabled,updated_at FROM pricing_rates ORDER BY operation_kind").map_err(storage)?;
            let rows=s.query_map([],map_rate).map_err(storage)?;
            rows.map(|r|r.map_err(storage)).collect()
        })
    }
    fn record_financial_transaction(&self,mut i:FinancialTransactionInput)->Result<FinancialTransactionRecord,RepoError>{
        if !matches!(i.kind.as_str(),"income"|"expense"|"refund")||i.amount_rial<=0{return Err(RepoError::Validation("Transaction must be income, expense, or refund with a positive amount".into()));}
        validate_currency(&i.entry_currency)?;i.category=clean(&i.category,100,"Category")?;
        i.description=optional(i.description,2000,"Description")?;i.order_id=i.order_id.map(|v|valid_id(&v)).transpose()?;
        i.occurred_at=optional(i.occurred_at,40,"Occurred-at date")?;
        let (occurred_at,_)=validate_period(ReportDateRange{from_utc:i.occurred_at.clone(),to_utc:None})?;
        i.occurred_at=occurred_at;
        let id=Uuid::now_v7().to_string();
        self.with_connection(|c|{
            c.execute("INSERT INTO financial_transactions(id,kind,amount_rial,entry_currency,category,description,order_id,occurred_at,created_at) VALUES(?1,?2,?3,?4,?5,?6,?7,COALESCE(?8,strftime('%Y-%m-%dT%H:%M:%fZ','now')),strftime('%Y-%m-%dT%H:%M:%fZ','now'))",params![id,i.kind,i.amount_rial,i.entry_currency,i.category,i.description,i.order_id,i.occurred_at]).map_err(storage)?;
            financial(c,&id)?.ok_or_else(||RepoError::Storage("Financial transaction could not be loaded".into()))
        })
    }
    fn list_financial_transactions(&self)->Result<Vec<FinancialTransactionRecord>,RepoError>{
        self.with_connection(|c|{
            let mut s=c.prepare("SELECT id FROM financial_transactions ORDER BY occurred_at DESC,id DESC").map_err(storage)?;
            let ids=s.query_map([],|r|r.get::<_,String>(0)).map_err(storage)?.collect::<Result<Vec<_>,_>>().map_err(storage)?;
            ids.iter().map(|v|financial(c,v)?.ok_or_else(||RepoError::Storage("Transaction disappeared".into()))).collect()
        })
    }
    fn financial_summary(&self)->Result<FinancialSummary,RepoError>{
        self.financial_summary_for_period(ReportDateRange::default())
    }
    fn financial_summary_for_period(&self,range:ReportDateRange)->Result<FinancialSummary,RepoError>{
        let (from,to)=validate_period(range)?;
        self.with_connection(|c|{
            let (income,expense,refund):(i64,i64,i64)=c.query_row(
                "SELECT COALESCE(SUM(CASE WHEN kind='income' THEN amount_rial ELSE 0 END),0),COALESCE(SUM(CASE WHEN kind='expense' THEN amount_rial ELSE 0 END),0),COALESCE(SUM(CASE WHEN kind='refund' THEN amount_rial ELSE 0 END),0) FROM financial_transactions WHERE (?1 IS NULL OR occurred_at>=?1) AND (?2 IS NULL OR occurred_at<?2)",
                params![from,to],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?))
            ).map_err(storage)?;
            let net=income.checked_sub(expense).and_then(|v|v.checked_sub(refund)).ok_or_else(||RepoError::Storage("Financial summary overflow".into()))?;
            Ok(FinancialSummary{income_rial:income,expense_rial:expense,refund_rial:refund,net_rial:net})
        })
    }

    fn create_order_cost(&self,mut i:OrderCostInput)->Result<OrderCostRecord,RepoError>{
        i.order_id=valid_id(&i.order_id)?;i.order_item_id=i.order_item_id.map(|v|valid_id(&v)).transpose()?;i.material_id=i.material_id.map(|v|valid_id(&v)).transpose()?;
        if !matches!(i.cost_type.as_str(),"material"|"cutting"|"engraving"|"labor"|"overhead"|"other")||i.amount_rial<0{return Err(RepoError::Validation("Invalid order cost type or negative amount".into()));}
        i.description=clean(&i.description,300,"Cost description")?;let id=Uuid::now_v7().to_string();
        self.with_connection(|c|{
            let tx=c.transaction().map_err(storage)?;
            let exists:i64=tx.query_row("SELECT COUNT(*) FROM orders WHERE id=?1 AND archived_at IS NULL",params![i.order_id],|r|r.get(0)).map_err(storage)?;
            if exists!=1{return Err(RepoError::NotFound("Active order not found".into()));}
            if let Some(item)=&i.order_item_id{let n:i64=tx.query_row("SELECT COUNT(*) FROM order_items WHERE id=?1 AND order_id=?2",params![item,i.order_id],|r|r.get(0)).map_err(storage)?;if n!=1{return Err(RepoError::Validation("Cost item must belong to the selected order".into()));}}
            tx.execute("INSERT INTO order_cost_items(id,order_id,order_item_id,material_id,cost_type,description,amount_rial,created_at) VALUES(?1,?2,?3,?4,?5,?6,?7,strftime('%Y-%m-%dT%H:%M:%fZ','now'))",params![id,i.order_id,i.order_item_id,i.material_id,i.cost_type,i.description,i.amount_rial]).map_err(storage)?;
            tx.commit().map_err(storage)?;order_cost(c,&id)?.ok_or_else(||RepoError::Storage("Order cost could not be loaded".into()))
        })
    }
    fn list_order_costs(&self,id:&str)->Result<Vec<OrderCostRecord>,RepoError>{
        let id=valid_id(id)?;self.with_connection(|c|{let mut q=c.prepare("SELECT id,order_id,order_item_id,material_id,cost_type,description,amount_rial,created_at FROM order_cost_items WHERE order_id=?1 ORDER BY created_at,id").map_err(storage)?;let rows=q.query_map(params![id],map_order_cost).map_err(storage)?;rows.map(|r|r.map_err(storage)).collect()})
    }
    fn customer_balances(&self)->Result<Vec<CustomerBalanceRecord>,RepoError>{
        self.with_connection(|c|{let mut q=c.prepare("SELECT c.id,c.name,COALESCE((SELECT SUM(oi.line_total_rial) FROM orders o JOIN order_items oi ON oi.order_id=o.id WHERE o.customer_id=c.id AND o.archived_at IS NULL AND o.status IN ('confirmed','in_production','ready','completed')),0),COALESCE((SELECT SUM(CASE p.direction WHEN 'receipt' THEN p.amount_rial ELSE -p.amount_rial END) FROM orders o JOIN payments p ON p.order_id=o.id WHERE o.customer_id=c.id AND o.archived_at IS NULL AND o.status IN ('confirmed','in_production','ready','completed')),0),COALESCE((SELECT SUM(oi.line_total_rial) FROM orders o JOIN order_items oi ON oi.order_id=o.id WHERE o.customer_id=c.id AND o.archived_at IS NULL AND o.status IN ('confirmed','in_production','ready','completed')),0)-COALESCE((SELECT SUM(CASE p.direction WHEN 'receipt' THEN p.amount_rial ELSE -p.amount_rial END) FROM orders o JOIN payments p ON p.order_id=o.id WHERE o.customer_id=c.id AND o.archived_at IS NULL AND o.status IN ('confirmed','in_production','ready','completed')),0) FROM customers c WHERE c.archived_at IS NULL ORDER BY c.name COLLATE NOCASE").map_err(storage)?;let rows=q.query_map([],|r|{let total:i64=r.get(2)?;let paid:i64=r.get(3)?;Ok(CustomerBalanceRecord{customer_id:r.get(0)?,customer_name:r.get(1)?,order_total_rial:total,paid_rial:paid,balance_rial:r.get(4)?})}).map_err(storage)?;rows.map(|r|r.map_err(storage)).collect()})
    }
    fn profit_loss_report(&self)->Result<ProfitLossReport,RepoError>{
        self.profit_loss_report_for_period(ReportDateRange::default())
    }
    fn profit_loss_report_for_period(&self,range:ReportDateRange)->Result<ProfitLossReport,RepoError>{
        let (from,to)=validate_period(range)?;
        self.with_connection(|c|{
            // Sales and order-linked direct costs use order creation time; cash movements
            // and standalone expenses use their own effective timestamps.
            let sales:i64=c.query_row("SELECT COALESCE(SUM(oi.line_total_rial),0) FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE o.archived_at IS NULL AND o.status IN ('confirmed','in_production','ready','completed') AND (?1 IS NULL OR o.created_at>=?1) AND (?2 IS NULL OR o.created_at<?2)",params![from,to],|r|r.get(0)).map_err(storage)?;
            let mut item_costs=0i64;
            {
                let mut q=c.prepare("SELECT oi.material_cost_rial,oi.cutting_length_mm,oi.engraving_time_ms,oi.cutting_rate_rial_per_meter,oi.engraving_rate_rial_per_minute,oi.additional_cost_rial FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE o.archived_at IS NULL AND o.status IN ('confirmed','in_production','ready','completed') AND (?1 IS NULL OR o.created_at>=?1) AND (?2 IS NULL OR o.created_at<?2)").map_err(storage)?;
                let rows=q.query_map(params![from,to],|r|Ok((r.get::<_,Option<i64>>(0)?,r.get::<_,Option<i64>>(1)?,r.get::<_,Option<i64>>(2)?,r.get::<_,Option<i64>>(3)?,r.get::<_,Option<i64>>(4)?,r.get::<_,i64>(5)?))).map_err(storage)?;
                for row in rows {
                    let (material,length,engraving,cut_rate,engrave_rate,additional)=row.map_err(storage)?;
                    let cutting=match (length.unwrap_or(0),cut_rate) {
                        (0,_)=>0,
                        (mm,Some(rate))=>mm.checked_mul(rate).and_then(|v|v.checked_add(500)).map(|v|v/1000).ok_or_else(||RepoError::Storage("Cutting cost snapshot overflow".into()))?,
                        (_,None)=>return Err(RepoError::Validation("Cannot calculate profit: an order item has cutting length but no saved cutting rate".into())),
                    };
                    let engraving=match (engraving.unwrap_or(0),engrave_rate) {
                        (0,_)=>0,
                        (ms,Some(rate))=>ms.checked_mul(rate).and_then(|v|v.checked_add(30000)).map(|v|v/60000).ok_or_else(||RepoError::Storage("Engraving cost snapshot overflow".into()))?,
                        (_,None)=>return Err(RepoError::Validation("Cannot calculate profit: an order item has engraving time but no saved engraving rate".into())),
                    };
                    let line_cost=material.unwrap_or(0).checked_add(additional).and_then(|v|v.checked_add(cutting)).and_then(|v|v.checked_add(engraving)).ok_or_else(||RepoError::Storage("Order item cost overflow".into()))?;
                    item_costs=item_costs.checked_add(line_cost).ok_or_else(||RepoError::Storage("Order item costs total overflow".into()))?;
                }
            }
            let manual_costs:i64=c.query_row("SELECT COALESCE(SUM(oc.amount_rial),0) FROM order_cost_items oc JOIN orders o ON o.id=oc.order_id WHERE o.archived_at IS NULL AND o.status IN ('confirmed','in_production','ready','completed') AND (?1 IS NULL OR o.created_at>=?1) AND (?2 IS NULL OR o.created_at<?2)",params![from,to],|r|r.get(0)).map_err(storage)?;
            let expenses:i64=c.query_row("SELECT COALESCE(SUM(amount_rial),0) FROM financial_transactions WHERE kind='expense' AND (?1 IS NULL OR occurred_at>=?1) AND (?2 IS NULL OR occurred_at<?2)",params![from,to],|r|r.get(0)).map_err(storage)?;
            let receipts:i64=c.query_row("SELECT COALESCE(SUM(amount_rial),0) FROM payments WHERE direction='receipt' AND (?1 IS NULL OR paid_at>=?1) AND (?2 IS NULL OR paid_at<?2)",params![from,to],|r|r.get(0)).map_err(storage)?;
            let refunds:i64=c.query_row("SELECT COALESCE(SUM(amount_rial),0) FROM payments WHERE direction='refund' AND (?1 IS NULL OR paid_at>=?1) AND (?2 IS NULL OR paid_at<?2)",params![from,to],|r|r.get(0)).map_err(storage)?;
            let other_income:i64=c.query_row("SELECT COALESCE(SUM(amount_rial),0) FROM financial_transactions WHERE kind='income' AND payment_id IS NULL AND (?1 IS NULL OR occurred_at>=?1) AND (?2 IS NULL OR occurred_at<?2)",params![from,to],|r|r.get(0)).map_err(storage)?;
            let other_refunds:i64=c.query_row("SELECT COALESCE(SUM(amount_rial),0) FROM financial_transactions WHERE kind='refund' AND payment_id IS NULL AND (?1 IS NULL OR occurred_at>=?1) AND (?2 IS NULL OR occurred_at<?2)",params![from,to],|r|r.get(0)).map_err(storage)?;
            let costs=item_costs.checked_add(manual_costs).ok_or_else(||RepoError::Storage("Order cost total overflow".into()))?;
            let gross=sales.checked_sub(costs).ok_or_else(||RepoError::Storage("Gross profit overflow".into()))?;
            let cash=receipts.checked_add(other_income).and_then(|v|v.checked_sub(refunds)).and_then(|v|v.checked_sub(other_refunds)).and_then(|v|v.checked_sub(expenses)).ok_or_else(||RepoError::Storage("Cash net overflow".into()))?;
            Ok(ProfitLossReport{sales_rial:sales,order_costs_rial:costs,other_expenses_rial:expenses,receipts_rial:receipts,refunds_rial:refunds,cash_net_rial:cash,gross_profit_rial:gross})
        })
    }


    fn calculate_manual_price(&self,i:ManualPriceInput)->Result<ManualPriceEstimate,RepoError>{
        if i.cutting_length_mm<0||i.engraving_time_ms<0||i.material_cost_rial<0||i.additional_cost_rial<0||!(0..=100000).contains(&i.markup_basis_points){return Err(RepoError::Validation("Lengths, time and costs must be non-negative; markup must be between 0 and 100000 basis points".into()));}
        self.with_connection(|c|{
            let (cut_rate,cut_enabled):(Option<i64>,i64)=c.query_row("SELECT rate_rial,is_enabled FROM pricing_rates WHERE operation_kind='cutting' AND billing_unit='per_meter'",[],|r|Ok((r.get(0)?,r.get(1)?))).optional().map_err(storage)?.unwrap_or((None,0));
            let (engrave_rate,engrave_enabled):(Option<i64>,i64)=c.query_row("SELECT rate_rial,is_enabled FROM pricing_rates WHERE operation_kind='engraving' AND billing_unit='per_minute'",[],|r|Ok((r.get(0)?,r.get(1)?))).optional().map_err(storage)?.unwrap_or((None,0));
            let cutting=if i.cutting_length_mm==0{0}else if cut_enabled!=0{let rate=cut_rate.ok_or_else(||RepoError::Validation("Cutting rate is enabled but has no configured amount".into()))?;i.cutting_length_mm.checked_mul(rate).and_then(|v|v.checked_add(500)).map(|v|v/1000).ok_or_else(||RepoError::Validation("Cutting price calculation overflow".into()))?}else{return Err(RepoError::Validation("Configure and enable a cutting rate before calculating this estimate".into()));};
            let engraving=if i.engraving_time_ms==0{0}else if engrave_enabled!=0{let rate=engrave_rate.ok_or_else(||RepoError::Validation("Engraving rate is enabled but has no configured amount".into()))?;i.engraving_time_ms.checked_mul(rate).and_then(|v|v.checked_add(30000)).map(|v|v/60000).ok_or_else(||RepoError::Validation("Engraving price calculation overflow".into()))?}else{return Err(RepoError::Validation("Configure and enable an engraving rate before calculating this estimate".into()));};
            let direct=cutting.checked_add(engraving).and_then(|v|v.checked_add(i.material_cost_rial)).and_then(|v|v.checked_add(i.additional_cost_rial)).ok_or_else(||RepoError::Validation("Direct cost total overflow".into()))?;
            let markup=direct.checked_mul(i.markup_basis_points).and_then(|v|v.checked_add(5000)).map(|v|v/10000).ok_or_else(||RepoError::Validation("Markup calculation overflow".into()))?;
            let suggested=direct.checked_add(markup).ok_or_else(||RepoError::Validation("Suggested price overflow".into()))?;
            Ok(ManualPriceEstimate{cutting_cost_rial:cutting,engraving_cost_rial:engraving,material_cost_rial:i.material_cost_rial,additional_cost_rial:i.additional_cost_rial,direct_cost_rial:direct,markup_rial:markup,suggested_price_rial:suggested})
        })
    }

}

fn validate_period(range:ReportDateRange)->Result<(Option<String>,Option<String>),RepoError>{
    fn valid_utc(value:&str)->bool{
        let b=value.as_bytes();
        if b.len()!=20 || b[4]!=b'-' || b[7]!=b'-' || b[10]!=b'T' || b[13]!=b':' || b[16]!=b':' || b[19]!=b'Z' { return false; }
        for (i,ch) in b.iter().enumerate(){if ![4,7,10,13,16,19].contains(&i) && !ch.is_ascii_digit(){return false;}}
        let num=|a:usize,z:usize| std::str::from_utf8(&b[a..z]).ok().and_then(|v|v.parse::<u32>().ok());
        let (Some(y),Some(m),Some(d),Some(h),Some(min),Some(sec))=(num(0,4),num(5,7),num(8,10),num(11,13),num(14,16),num(17,19)) else{return false;};
        let leap=y%4==0 && (y%100!=0 || y%400==0);
        let days=match m{1|3|5|7|8|10|12=>31,4|6|9|11=>30,2=>if leap{29}else{28},_=>return false};
        y>0 && d>=1 && d<=days && h<=23 && min<=59 && sec<=59
    }
    let from=range.from_utc.map(|v|{if valid_utc(&v){Ok(v)}else{Err(RepoError::Validation("from_utc must be a valid UTC timestamp in YYYY-MM-DDTHH:MM:SSZ format".into()))}}).transpose()?;
    let to=range.to_utc.map(|v|{if valid_utc(&v){Ok(v)}else{Err(RepoError::Validation("to_utc must be a valid UTC timestamp in YYYY-MM-DDTHH:MM:SSZ format".into()))}}).transpose()?;
    if let (Some(a),Some(b))=(&from,&to){if a>=b{return Err(RepoError::Validation("from_utc must be earlier than to_utc; the end is exclusive".into()));}}
    Ok((from,to))
}

fn map_order_cost(r:&rusqlite::Row<'_>)->rusqlite::Result<OrderCostRecord>{Ok(OrderCostRecord{id:r.get(0)?,order_id:r.get(1)?,order_item_id:r.get(2)?,material_id:r.get(3)?,cost_type:r.get(4)?,description:r.get(5)?,amount_rial:r.get(6)?,created_at:r.get(7)?})}
fn order_cost(c:&rusqlite::Connection,id:&str)->Result<Option<OrderCostRecord>,RepoError>{c.query_row("SELECT id,order_id,order_item_id,material_id,cost_type,description,amount_rial,created_at FROM order_cost_items WHERE id=?1",params![id],map_order_cost).optional().map_err(storage)}

fn valid_id(v:&str)->Result<String,RepoError>{let v=v.trim();if v.is_empty()||v.len()>64{return Err(RepoError::Validation("ID must contain 1–64 characters".into()));}Ok(v.into())}
fn clean(v:&str,max:usize,field:&str)->Result<String,RepoError>{let v=v.trim();if v.is_empty()||v.len()>max{return Err(RepoError::Validation(format!("{field} must contain 1–{max} characters")));}Ok(v.into())}
fn optional(v:Option<String>,max:usize,field:&str)->Result<Option<String>,RepoError>{let v=v.map(|x|x.trim().to_string()).filter(|x|!x.is_empty());if v.as_ref().is_some_and(|x|x.len()>max){return Err(RepoError::Validation(format!("{field} exceeds {max} characters")));}Ok(v)}
fn validate_currency(v:&str)->Result<(),RepoError>{if v=="IRT"||v=="IRR"{Ok(())}else{Err(RepoError::Validation("Currency must be IRT or IRR".into()))}}
fn storage(e:rusqlite::Error)->RepoError{RepoError::Storage(format!("SQLite operation failed: {e}"))}
fn material(c:&rusqlite::Connection,id:&str)->Result<Option<MaterialRecord>,RepoError>{
 c.query_row("SELECT m.id,m.name,m.material_type,m.thickness_microns,m.stock_unit,m.unit_cost_rial,m.entry_currency,m.low_stock_milli,m.is_active,COALESCE((SELECT SUM(quantity_delta_milli) FROM inventory_movements WHERE material_id=m.id),0),CASE WHEN m.low_stock_milli IS NOT NULL AND COALESCE((SELECT SUM(quantity_delta_milli) FROM inventory_movements WHERE material_id=m.id),0)<=m.low_stock_milli THEN 1 ELSE 0 END,m.created_at,m.updated_at FROM materials m WHERE m.id=?1",params![id],|r|Ok(MaterialRecord{id:r.get(0)?,name:r.get(1)?,material_type:r.get(2)?,thickness_microns:r.get(3)?,stock_unit:r.get(4)?,unit_cost_rial:r.get(5)?,entry_currency:r.get(6)?,low_stock_milli:r.get(7)?,is_active:r.get::<_,i64>(8)?!=0,stock_milli:r.get(9)?,is_low_stock:r.get::<_,i64>(10)?!=0,created_at:r.get(11)?,updated_at:r.get(12)?})).optional().map_err(storage)
}
fn movement(c:&rusqlite::Connection,id:&str)->Result<Option<InventoryMovementRecord>,RepoError>{
 c.query_row("SELECT id,material_id,movement_type,quantity_delta_milli,unit_cost_rial,order_item_id,reference,notes,created_at FROM inventory_movements WHERE id=?1",params![id],|r|Ok(InventoryMovementRecord{id:r.get(0)?,material_id:r.get(1)?,movement_type:r.get(2)?,quantity_delta_milli:r.get(3)?,unit_cost_rial:r.get(4)?,order_item_id:r.get(5)?,reference:r.get(6)?,notes:r.get(7)?,created_at:r.get(8)?})).optional().map_err(storage)
}
fn map_rate(r:&rusqlite::Row<'_>)->rusqlite::Result<PricingRateRecord>{Ok(PricingRateRecord{id:r.get(0)?,operation_kind:r.get(1)?,billing_unit:r.get(2)?,rate_rial:r.get(3)?,entry_currency:r.get(4)?,is_enabled:r.get::<_,i64>(5)?!=0,updated_at:r.get(6)?})}
fn financial(c:&rusqlite::Connection,id:&str)->Result<Option<FinancialTransactionRecord>,RepoError>{
 c.query_row("SELECT id,kind,amount_rial,entry_currency,category,description,order_id,payment_id,occurred_at,created_at FROM financial_transactions WHERE id=?1",params![id],|r|Ok(FinancialTransactionRecord{id:r.get(0)?,kind:r.get(1)?,amount_rial:r.get(2)?,entry_currency:r.get(3)?,category:r.get(4)?,description:r.get(5)?,order_id:r.get(6)?,payment_id:r.get(7)?,occurred_at:r.get(8)?,created_at:r.get(9)?})).optional().map_err(storage)
}
