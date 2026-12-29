//! Typed customer and product repository operations for Workstream 3.
use super::{RepoError, SqliteLocalRepository};
use rusqlite::{params, OptionalExtension};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct CustomerInput {
    pub name: String,
    pub phone: Option<String>,
    pub email: Option<String>,
    pub address: Option<String>,
    pub notes: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct CustomerRecord {
    pub id: String,
    pub name: String,
    pub phone: Option<String>,
    pub email: Option<String>,
    pub address: Option<String>,
    pub notes: Option<String>,
    pub created_at: String,
    pub updated_at: String,
    pub archived_at: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ProductInput {
    pub sku: Option<String>,
    pub name: String,
    pub description: Option<String>,
    pub specifications_json: String,
    pub material_id: Option<String>,
    pub material_quantity_milli: Option<i64>,
    pub base_price_rial: Option<i64>,
    pub entry_currency: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ProductRecord {
    pub id: String,
    pub sku: Option<String>,
    pub name: String,
    pub description: Option<String>,
    pub specifications_json: String,
    pub material_id: Option<String>,
    pub material_quantity_milli: Option<i64>,
    pub base_price_rial: Option<i64>,
    pub entry_currency: String,
    pub created_at: String,
    pub updated_at: String,
    pub archived_at: Option<String>,
}

pub trait ManagementRepository: Send + Sync {
    fn create_customer(&self, input: CustomerInput) -> Result<CustomerRecord, RepoError>;
    fn get_customer(&self, id: &str) -> Result<Option<CustomerRecord>, RepoError>;
    fn list_customers(&self, include_archived: bool) -> Result<Vec<CustomerRecord>, RepoError>;
    fn update_customer(&self, id: &str, input: CustomerInput) -> Result<CustomerRecord, RepoError>;
    fn archive_customer(&self, id: &str) -> Result<(), RepoError>;

    fn create_product(&self, input: ProductInput) -> Result<ProductRecord, RepoError>;
    fn get_product(&self, id: &str) -> Result<Option<ProductRecord>, RepoError>;
    fn list_products(&self, include_archived: bool) -> Result<Vec<ProductRecord>, RepoError>;
    fn update_product(&self, id: &str, input: ProductInput) -> Result<ProductRecord, RepoError>;
    fn archive_product(&self, id: &str) -> Result<(), RepoError>;
    fn create_order(&self, input: OrderInput) -> Result<OrderRecord, RepoError>;
    fn get_order(&self, id: &str) -> Result<Option<OrderRecord>, RepoError>;
    fn list_orders(&self, customer_id: Option<String>, status: Option<String>) -> Result<Vec<OrderRecord>, RepoError>;
    fn update_order(&self, id: &str, input: OrderInput) -> Result<OrderRecord, RepoError>;
    fn transition_order_status(&self, id: &str, status: String) -> Result<OrderRecord, RepoError>;
    fn archive_order(&self, id: &str) -> Result<(), RepoError>;
    fn record_payment(&self, input: PaymentInput) -> Result<PaymentRecord, RepoError>;
    fn list_payments(&self, order_id: &str) -> Result<Vec<PaymentRecord>, RepoError>;
}

impl ManagementRepository for SqliteLocalRepository {
    fn create_customer(&self, input: CustomerInput) -> Result<CustomerRecord, RepoError> {
        let input = validate_customer(input)?;
        let id = Uuid::now_v7().to_string();
        self.with_connection(|conn| {
            conn.execute(
                "INSERT INTO customers(id,name,phone,email,address,notes,created_at,updated_at)
                 VALUES(?1,?2,?3,?4,?5,?6,strftime('%Y-%m-%dT%H:%M:%fZ','now'),strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                params![id,input.name,input.phone,input.email,input.address,input.notes],
            ).map_err(|e| RepoError::Storage(format!("Create customer failed: {e}")))?;
            query_customer(conn, &id)?.ok_or_else(|| RepoError::Storage("Created customer could not be reloaded".into()))
        })
    }

    fn get_customer(&self, id: &str) -> Result<Option<CustomerRecord>, RepoError> {
        let id = validate_id(id)?;
        self.with_connection(|conn| query_customer(conn, &id))
    }

    fn list_customers(&self, include_archived: bool) -> Result<Vec<CustomerRecord>, RepoError> {
        self.with_connection(|conn| {
            let sql = if include_archived {
                "SELECT id,name,phone,email,address,notes,created_at,updated_at,archived_at FROM customers ORDER BY name COLLATE NOCASE,id"
            } else {
                "SELECT id,name,phone,email,address,notes,created_at,updated_at,archived_at FROM customers WHERE archived_at IS NULL ORDER BY name COLLATE NOCASE,id"
            };
            let mut stmt=conn.prepare(sql).map_err(|e| RepoError::Storage(format!("List customers failed: {e}")))?;
            let rows=stmt.query_map([], map_customer).map_err(|e| RepoError::Storage(format!("List customers failed: {e}")))?;
            rows.map(|row| row.map_err(|e| RepoError::Storage(format!("Read customer failed: {e}")))).collect()
        })
    }

    fn update_customer(&self, id: &str, input: CustomerInput) -> Result<CustomerRecord, RepoError> {
        let id=validate_id(id)?;
        let input=validate_customer(input)?;
        self.with_connection(|conn| {
            let changed=conn.execute(
                "UPDATE customers SET name=?2,phone=?3,email=?4,address=?5,notes=?6,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                 WHERE id=?1 AND archived_at IS NULL",
                params![id,input.name,input.phone,input.email,input.address,input.notes],
            ).map_err(|e| RepoError::Storage(format!("Update customer failed: {e}")))?;
            if changed==0 { return Err(RepoError::NotFound("Active customer not found".into())); }
            query_customer(conn,&id)?.ok_or_else(|| RepoError::NotFound("Customer not found after update".into()))
        })
    }

    fn archive_customer(&self, id: &str) -> Result<(), RepoError> {
        let id=validate_id(id)?;
        self.with_connection(|conn| {
            let tx=conn.transaction().map_err(|e|RepoError::Storage(format!("Begin customer archive failed: {e}")))?;
            let active:i64=tx.query_row("SELECT COUNT(*) FROM customers WHERE id=?1 AND archived_at IS NULL",params![id],|r|r.get(0))
                .map_err(|e|RepoError::Storage(format!("Check customer before archive failed: {e}")))?;
            if active==0{return Err(RepoError::NotFound("Active customer not found".into()));}
            let balance:i64=tx.query_row(
                "SELECT
                   COALESCE((SELECT SUM(oi.line_total_rial) FROM orders o JOIN order_items oi ON oi.order_id=o.id
                     WHERE o.customer_id=?1 AND o.archived_at IS NULL AND o.status IN ('confirmed','in_production','ready','completed')),0)
                   - COALESCE((SELECT SUM(CASE p.direction WHEN 'receipt' THEN p.amount_rial ELSE -p.amount_rial END)
                     FROM orders o JOIN payments p ON p.order_id=o.id
                     WHERE o.customer_id=?1 AND o.archived_at IS NULL AND o.status IN ('confirmed','in_production','ready','completed')),0)",
                params![id],|r|r.get(0)
            ).map_err(|e|RepoError::Storage(format!("Check customer balance before archive failed: {e}")))?;
            if balance!=0{return Err(RepoError::Validation("A customer with an outstanding balance or credit cannot be archived".into()));}
            tx.execute("UPDATE customers SET archived_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?1 AND archived_at IS NULL",params![id])
                .map_err(|e|RepoError::Storage(format!("Archive customer failed: {e}")))?;
            tx.commit().map_err(|e|RepoError::Storage(format!("Commit customer archive failed: {e}")))?;
            Ok(())
        })
    }

    fn create_product(&self, input: ProductInput) -> Result<ProductRecord, RepoError> {
        let input=validate_product(input)?;
        let id=Uuid::now_v7().to_string();
        self.with_connection(|conn| {
            conn.execute(
                "INSERT INTO products(id,sku,name,description,specifications_json,material_id,material_quantity_milli,base_price_rial,entry_currency,created_at,updated_at)
                 VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,strftime('%Y-%m-%dT%H:%M:%fZ','now'),strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                params![id,input.sku,input.name,input.description,input.specifications_json,input.material_id,input.material_quantity_milli,input.base_price_rial,input.entry_currency],
            ).map_err(|e| RepoError::Storage(format!("Create product failed (SKU/material may already exist or be invalid): {e}")))?;
            query_product(conn,&id)?.ok_or_else(|| RepoError::Storage("Created product could not be reloaded".into()))
        })
    }

    fn get_product(&self, id: &str) -> Result<Option<ProductRecord>, RepoError> {
        let id=validate_id(id)?;
        self.with_connection(|conn| query_product(conn,&id))
    }

    fn list_products(&self, include_archived: bool) -> Result<Vec<ProductRecord>, RepoError> {
        self.with_connection(|conn| {
            let sql=if include_archived {
                "SELECT id,sku,name,description,specifications_json,material_id,material_quantity_milli,base_price_rial,entry_currency,created_at,updated_at,archived_at FROM products ORDER BY name COLLATE NOCASE,id"
            } else {
                "SELECT id,sku,name,description,specifications_json,material_id,material_quantity_milli,base_price_rial,entry_currency,created_at,updated_at,archived_at FROM products WHERE archived_at IS NULL ORDER BY name COLLATE NOCASE,id"
            };
            let mut stmt=conn.prepare(sql).map_err(|e| RepoError::Storage(format!("List products failed: {e}")))?;
            let rows=stmt.query_map([],map_product).map_err(|e| RepoError::Storage(format!("List products failed: {e}")))?;
            rows.map(|row| row.map_err(|e| RepoError::Storage(format!("Read product failed: {e}")))).collect()
        })
    }

    fn update_product(&self, id: &str, input: ProductInput) -> Result<ProductRecord, RepoError> {
        let id=validate_id(id)?;
        let input=validate_product(input)?;
        self.with_connection(|conn| {
            let changed=conn.execute(
                "UPDATE products SET sku=?2,name=?3,description=?4,specifications_json=?5,material_id=?6,material_quantity_milli=?7,base_price_rial=?8,entry_currency=?9,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                 WHERE id=?1 AND archived_at IS NULL",
                params![id,input.sku,input.name,input.description,input.specifications_json,input.material_id,input.material_quantity_milli,input.base_price_rial,input.entry_currency],
            ).map_err(|e| RepoError::Storage(format!("Update product failed (SKU/material may already exist or be invalid): {e}")))?;
            if changed==0 { return Err(RepoError::NotFound("Active product not found".into())); }
            query_product(conn,&id)?.ok_or_else(|| RepoError::NotFound("Product not found after update".into()))
        })
    }

    fn archive_product(&self, id: &str) -> Result<(), RepoError> {
        let id=validate_id(id)?;
        self.with_connection(|conn| {
            let changed=conn.execute(
                "UPDATE products SET archived_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                 WHERE id=?1 AND archived_at IS NULL",params![id]
            ).map_err(|e| RepoError::Storage(format!("Archive product failed: {e}")))?;
            if changed==0 { return Err(RepoError::NotFound("Active product not found".into())); }
            Ok(())
        })
    }
    fn create_order(&self, input: OrderInput) -> Result<OrderRecord, RepoError> {
        let input=validate_order(input)?;
        let id=Uuid::now_v7().to_string();
        self.with_connection(|conn| {
            let tx=conn.transaction().map_err(|e|RepoError::Storage(format!("Begin order transaction failed: {e}")))?;
            tx.execute(
                "INSERT INTO orders(id,order_number,customer_id,status,notes,created_at,updated_at)
                 VALUES(?1,?2,?3,?4,?5,strftime('%Y-%m-%dT%H:%M:%fZ','now'),strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                params![id,input.order_number,input.customer_id,input.status,input.notes]
            ).map_err(|e|RepoError::Storage(format!("Create order failed: {e}")))?;
            insert_order_items(&tx,&id,&input.items)?;
            tx.commit().map_err(|e|RepoError::Storage(format!("Commit order failed: {e}")))?;
            query_order(conn,&id)?.ok_or_else(||RepoError::Storage("Created order could not be reloaded".into()))
        })
    }

    fn get_order(&self,id:&str)->Result<Option<OrderRecord>,RepoError>{
        let id=validate_id(id)?;
        self.with_connection(|conn|query_order(conn,&id))
    }

    fn list_orders(&self,customer_id:Option<String>,status:Option<String>)->Result<Vec<OrderRecord>,RepoError>{
        let customer_id=customer_id.map(|v|validate_id(&v)).transpose()?;
        let status=status.map(|v|validate_status(&v)).transpose()?;
        self.with_connection(|conn|{
            let mut stmt=conn.prepare(
                "SELECT id FROM orders WHERE archived_at IS NULL
                 AND (?1 IS NULL OR customer_id=?1) AND (?2 IS NULL OR status=?2)
                 ORDER BY created_at DESC,id"
            ).map_err(|e|RepoError::Storage(format!("Prepare order list failed: {e}")))?;
            let ids=stmt.query_map(params![customer_id,status],|r|r.get::<_,String>(0))
                .map_err(|e|RepoError::Storage(format!("Query order list failed: {e}")))?
                .collect::<Result<Vec<_>,_>>().map_err(|e|RepoError::Storage(format!("Read order IDs failed: {e}")))?;
            ids.iter().map(|id|query_order(conn,id)?.ok_or_else(||RepoError::Storage("Listed order disappeared".into()))).collect()
        })
    }

    fn update_order(&self,id:&str,input:OrderInput)->Result<OrderRecord,RepoError>{
        let id=validate_id(id)?;
        let input=validate_order(input)?;
        self.with_connection(|conn|{
            let tx=conn.transaction().map_err(|e|RepoError::Storage(format!("Begin order update failed: {e}")))?;
            let current:String=tx.query_row("SELECT status FROM orders WHERE id=?1 AND archived_at IS NULL",params![id],|r|r.get(0))
                .optional().map_err(|e|RepoError::Storage(format!("Read order status failed: {e}")))?
                .ok_or_else(||RepoError::NotFound("Active order not found".into()))?;
            if !valid_status_transition(&current,&input.status) {return Err(RepoError::Validation(format!("Invalid order status transition: {current} -> {}",input.status)));}
            let payment_count:i64=tx.query_row("SELECT COUNT(*) FROM payments WHERE order_id=?1",params![id],|r|r.get(0))
                .map_err(|e|RepoError::Storage(format!("Check order payment history failed: {e}")))?;
            if payment_count>0{return Err(RepoError::Validation("Order details cannot be edited after a payment is recorded; use a separate adjustment workflow".into()));}
            let changed=tx.execute(
                "UPDATE orders SET order_number=?2,customer_id=?3,status=?4,notes=?5,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                 WHERE id=?1 AND archived_at IS NULL",
                params![id,input.order_number,input.customer_id,input.status,input.notes]
            ).map_err(|e|RepoError::Storage(format!("Update order failed: {e}")))?;
            if changed==0{return Err(RepoError::NotFound("Active order not found".into()));}
            tx.execute("DELETE FROM order_items WHERE order_id=?1",params![id])
                .map_err(|e|RepoError::Storage(format!("Replace order items failed: {e}")))?;
            insert_order_items(&tx,&id,&input.items)?;
            tx.commit().map_err(|e|RepoError::Storage(format!("Commit order update failed: {e}")))?;
            query_order(conn,&id)?.ok_or_else(||RepoError::NotFound("Updated order not found".into()))
        })
    }

    fn transition_order_status(&self,id:&str,status:String)->Result<OrderRecord,RepoError>{
        let id=validate_id(id)?;
        let status=validate_status(&status)?;
        self.with_connection(|conn|{
            let tx=conn.transaction().map_err(|e|RepoError::Storage(format!("Begin order status transition failed: {e}")))?;
            let current:String=tx.query_row("SELECT status FROM orders WHERE id=?1 AND archived_at IS NULL",params![id],|r|r.get(0))
                .optional().map_err(|e|RepoError::Storage(format!("Read order status failed: {e}")))?
                .ok_or_else(||RepoError::NotFound("Active order not found".into()))?;
            if !valid_status_transition(&current,&status){return Err(RepoError::Validation(format!("Invalid order status transition: {current} -> {status}")));}
            if status=="cancelled" {
                let net_paid:i64=tx.query_row(
                    "SELECT COALESCE(SUM(CASE direction WHEN 'receipt' THEN amount_rial ELSE -amount_rial END),0) FROM payments WHERE order_id=?1",
                    params![id],|r|r.get(0)
                ).map_err(|e|RepoError::Storage(format!("Check order settlement before cancellation failed: {e}")))?;
                if net_paid!=0 {
                    return Err(RepoError::Validation("An order with an outstanding receipt balance cannot be cancelled; record the full refunds first".into()));
                }
            }
            tx.execute("UPDATE orders SET status=?2,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?1",params![id,status])
                .map_err(|e|RepoError::Storage(format!("Transition order status failed: {e}")))?;
            tx.commit().map_err(|e|RepoError::Storage(format!("Commit order status transition failed: {e}")))?;
            query_order(conn,&id)?.ok_or_else(||RepoError::NotFound("Updated order not found".into()))
        })
    }

    fn archive_order(&self,id:&str)->Result<(),RepoError>{
        let id=validate_id(id)?;
        self.with_connection(|conn|{
            let tx=conn.transaction().map_err(|e|RepoError::Storage(format!("Begin order archive failed: {e}")))?;
            let status:String=tx.query_row("SELECT status FROM orders WHERE id=?1 AND archived_at IS NULL",params![id],|r|r.get(0))
                .optional().map_err(|e|RepoError::Storage(format!("Read order status before archive failed: {e}")))?
                .ok_or_else(||RepoError::NotFound("Active order not found".into()))?;
            if !matches!(status.as_str(),"draft"|"quoted"|"cancelled"){
                return Err(RepoError::Validation("Only draft, quoted, or cancelled orders can be archived; active sales must remain in financial reports".into()));
            }
            let has_payments:i64=tx.query_row("SELECT COUNT(*) FROM payments WHERE order_id=?1",params![id],|r|r.get(0))
                .map_err(|e|RepoError::Storage(format!("Check order payments failed: {e}")))?;
            if has_payments>0{return Err(RepoError::Validation("An order with payment history cannot be archived".into()));}
            let linked_records:i64=tx.query_row(
                "SELECT
                   (SELECT COUNT(*) FROM order_cost_items WHERE order_id=?1)
                   + (SELECT COUNT(*) FROM financial_transactions WHERE order_id=?1)
                   + (SELECT COUNT(*) FROM inventory_movements im JOIN order_items oi ON oi.id=im.order_item_id WHERE oi.order_id=?1)",
                params![id],|r|r.get(0)
            ).map_err(|e|RepoError::Storage(format!("Check linked order records before archive failed: {e}")))?;
            if linked_records>0{return Err(RepoError::Validation("An order with linked costs, financial transactions, or inventory movements cannot be archived".into()));}
            tx.execute("UPDATE orders SET archived_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?1 AND archived_at IS NULL",params![id])
                .map_err(|e|RepoError::Storage(format!("Archive order failed: {e}")))?;
            tx.commit().map_err(|e|RepoError::Storage(format!("Commit order archive failed: {e}")))?;
            Ok(())
        })
    }

    fn record_payment(&self,input:PaymentInput)->Result<PaymentRecord,RepoError>{
        let input=validate_payment(input)?;
        let id=Uuid::now_v7().to_string();
        self.with_connection(|conn|{
            let tx=conn.transaction().map_err(|e|RepoError::Storage(format!("Begin payment transaction failed: {e}")))?;
            let order_exists:i64=tx.query_row("SELECT COUNT(*) FROM orders WHERE id=?1 AND archived_at IS NULL",params![input.order_id],|r|r.get(0))
                .map_err(|e|RepoError::Storage(format!("Check payment order failed: {e}")))?;
            if order_exists!=1{return Err(RepoError::NotFound("Active order not found".into()));}
            let order_status:String=tx.query_row("SELECT status FROM orders WHERE id=?1",params![input.order_id],|r|r.get(0))
                .map_err(|e|RepoError::Storage(format!("Read payment order status failed: {e}")))?;
            if order_status=="cancelled" {
                return Err(RepoError::Validation("Payments and refunds cannot be recorded against a cancelled order".into()));
            }
            let kind=if input.direction=="receipt"{"income"}else{"refund"};
            if input.direction=="refund" {
                let related=input.related_payment_id.as_ref().expect("validated refund link");
                let (receipt_order,receipt_amount):(String,i64)=tx.query_row(
                    "SELECT order_id,amount_rial FROM payments WHERE id=?1 AND direction='receipt'",
                    params![related],|r|Ok((r.get(0)?,r.get(1)?))
                ).optional().map_err(|e|RepoError::Storage(format!("Read refund source failed: {e}")))?
                 .ok_or_else(||RepoError::Validation("Refund must reference an existing receipt".into()))?;
                if receipt_order!=input.order_id{return Err(RepoError::Validation("Refund source belongs to another order".into()));}
                let refunded:i64=tx.query_row("SELECT COALESCE(SUM(amount_rial),0) FROM payments WHERE related_payment_id=?1 AND direction='refund'",params![related],|r|r.get(0))
                    .map_err(|e|RepoError::Storage(format!("Read prior refunds failed: {e}")))?;
                if refunded.checked_add(input.amount_rial).filter(|v|*v<=receipt_amount).is_none(){
                    return Err(RepoError::Validation("Refund total cannot exceed the original receipt".into()));
                }
            }
            tx.execute(
                "INSERT INTO payments(id,order_id,direction,amount_rial,entry_currency,method,reference,related_payment_id,paid_at,created_at)
                 VALUES(?1,?2,?3,?4,?5,?6,?7,?8,COALESCE(?9,strftime('%Y-%m-%dT%H:%M:%fZ','now')),strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                params![id,input.order_id,input.direction,input.amount_rial,input.entry_currency,input.method,input.reference,input.related_payment_id,input.paid_at]
            ).map_err(|e|RepoError::Storage(format!("Record payment failed: {e}")))?;
            let category=if input.direction=="receipt"{"order_payment"}else{"order_refund"};
            tx.execute(
                "INSERT INTO financial_transactions(id,kind,amount_rial,entry_currency,category,description,order_id,payment_id,occurred_at,created_at)
                 VALUES(?1,?2,?3,?4,?5,?6,?7,?8,COALESCE(?9,strftime('%Y-%m-%dT%H:%M:%fZ','now')),strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                params![Uuid::now_v7().to_string(),kind,input.amount_rial,input.entry_currency,category,input.reference,input.order_id,id,input.paid_at]
            ).map_err(|e|RepoError::Storage(format!("Write financial payment entry failed: {e}")))?;
            tx.commit().map_err(|e|RepoError::Storage(format!("Commit payment failed: {e}")))?;
            query_payment(conn,&id)?.ok_or_else(||RepoError::Storage("Recorded payment could not be reloaded".into()))
        })
    }

    fn list_payments(&self,order_id:&str)->Result<Vec<PaymentRecord>,RepoError>{
        let order_id=validate_id(order_id)?;
        self.with_connection(|conn|{
            let mut stmt=conn.prepare("SELECT id,order_id,direction,amount_rial,entry_currency,method,reference,related_payment_id,paid_at,created_at FROM payments WHERE order_id=?1 ORDER BY paid_at,id")
                .map_err(|e|RepoError::Storage(format!("Prepare payments list failed: {e}")))?;
            let rows=stmt.query_map(params![order_id],map_payment).map_err(|e|RepoError::Storage(format!("Query payments failed: {e}")))?;
            rows.map(|r|r.map_err(|e|RepoError::Storage(format!("Read payment failed: {e}")))).collect()
        })
    }
}

fn validate_id(id: &str) -> Result<String, RepoError> {
    let value=id.trim();
    if value.is_empty() || value.len()>64 { return Err(RepoError::Validation("ID must contain 1–64 characters".into())); }
    Ok(value.to_string())
}

fn clean_optional(value: Option<String>, field: &str, max: usize) -> Result<Option<String>, RepoError> {
    let value=value.map(|v| v.trim().to_string()).filter(|v| !v.is_empty());
    if value.as_ref().is_some_and(|v| v.len()>max) {
        return Err(RepoError::Validation(format!("{field} exceeds {max} characters")));
    }
    Ok(value)
}

fn validate_customer(mut input: CustomerInput) -> Result<CustomerInput, RepoError> {
    input.name=input.name.trim().to_string();
    if input.name.is_empty() || input.name.len()>200 { return Err(RepoError::Validation("Customer name must contain 1–200 characters".into())); }
    input.phone=clean_optional(input.phone,"Phone",40)?;
    input.email=clean_optional(input.email,"Email",254)?;
    input.address=clean_optional(input.address,"Address",1000)?;
    input.notes=clean_optional(input.notes,"Notes",4000)?;
    if let Some(email)=&input.email {
        let mut parts=email.split('@');
        let local=parts.next().unwrap_or_default();
        let domain=parts.next().unwrap_or_default();
        if local.is_empty() || domain.len()<3 || !domain.contains('.') || parts.next().is_some() {
            return Err(RepoError::Validation("Email address is invalid".into()));
        }
    }
    Ok(input)
}

fn validate_product(mut input: ProductInput) -> Result<ProductInput, RepoError> {
    input.name=input.name.trim().to_string();
    if input.name.is_empty() || input.name.len()>200 { return Err(RepoError::Validation("Product name must contain 1–200 characters".into())); }
    input.sku=clean_optional(input.sku,"SKU",80)?;
    input.description=clean_optional(input.description,"Description",4000)?;
    if input.entry_currency!="IRT" && input.entry_currency!="IRR" { return Err(RepoError::Validation("Entry currency must be IRT or IRR".into())); }
    if input.base_price_rial.is_some_and(|v|v<0) { return Err(RepoError::Validation("Base price cannot be negative".into())); }
    if input.material_quantity_milli.is_some_and(|v|v<0) { return Err(RepoError::Validation("Material quantity cannot be negative".into())); }
    if let Some(id)=&input.material_id { input.material_id=Some(validate_id(id)?); }
    let parsed: Value=serde_json::from_str(&input.specifications_json)
        .map_err(|_| RepoError::Validation("Product specifications must be valid JSON".into()))?;
    if !parsed.is_object() { return Err(RepoError::Validation("Product specifications must be a JSON object".into())); }
    input.specifications_json=parsed.to_string();
    Ok(input)
}

fn query_customer(conn: &rusqlite::Connection,id:&str)->Result<Option<CustomerRecord>,RepoError>{
    conn.query_row(
        "SELECT id,name,phone,email,address,notes,created_at,updated_at,archived_at FROM customers WHERE id=?1",
        params![id],map_customer
    ).optional().map_err(|e|RepoError::Storage(format!("Get customer failed: {e}")))
}
fn map_customer(row:&rusqlite::Row<'_>)->rusqlite::Result<CustomerRecord>{
    Ok(CustomerRecord{id:row.get(0)?,name:row.get(1)?,phone:row.get(2)?,email:row.get(3)?,address:row.get(4)?,notes:row.get(5)?,created_at:row.get(6)?,updated_at:row.get(7)?,archived_at:row.get(8)?})
}
fn query_product(conn:&rusqlite::Connection,id:&str)->Result<Option<ProductRecord>,RepoError>{
    conn.query_row(
        "SELECT id,sku,name,description,specifications_json,material_id,material_quantity_milli,base_price_rial,entry_currency,created_at,updated_at,archived_at FROM products WHERE id=?1",
        params![id],map_product
    ).optional().map_err(|e|RepoError::Storage(format!("Get product failed: {e}")))
}
fn map_product(row:&rusqlite::Row<'_>)->rusqlite::Result<ProductRecord>{
    Ok(ProductRecord{id:row.get(0)?,sku:row.get(1)?,name:row.get(2)?,description:row.get(3)?,specifications_json:row.get(4)?,material_id:row.get(5)?,material_quantity_milli:row.get(6)?,base_price_rial:row.get(7)?,entry_currency:row.get(8)?,created_at:row.get(9)?,updated_at:row.get(10)?,archived_at:row.get(11)?})
}


// ---- Orders, immutable line snapshots, and payment ledger -----------------
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OrderItemInput {
    pub product_id: Option<String>,
    pub description: String,
    pub quantity_milli: i64,
    pub unit_price_rial: i64,
    pub material_cost_rial: Option<i64>,
    pub cutting_length_mm: Option<i64>,
    pub engraving_time_ms: Option<i64>,
    pub cutting_rate_rial_per_meter: Option<i64>,
    pub engraving_rate_rial_per_minute: Option<i64>,
    pub additional_cost_rial: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OrderInput {
    pub order_number: String,
    pub customer_id: Option<String>,
    pub status: String,
    pub notes: Option<String>,
    pub items: Vec<OrderItemInput>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OrderItemRecord {
    pub id: String,
    pub order_id: String,
    pub product_id: Option<String>,
    pub description_snapshot: String,
    pub quantity_milli: i64,
    pub unit_price_rial: i64,
    pub line_total_rial: i64,
    pub material_cost_rial: Option<i64>,
    pub cutting_length_mm: Option<i64>,
    pub engraving_time_ms: Option<i64>,
    pub cutting_rate_rial_per_meter: Option<i64>,
    pub engraving_rate_rial_per_minute: Option<i64>,
    pub additional_cost_rial: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OrderRecord {
    pub id: String,
    pub order_number: String,
    pub customer_id: Option<String>,
    pub status: String,
    pub notes: Option<String>,
    pub created_at: String,
    pub updated_at: String,
    pub archived_at: Option<String>,
    pub items: Vec<OrderItemRecord>,
    pub total_rial: i64,
    pub paid_rial: i64,
    pub balance_rial: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct PaymentInput {
    pub order_id: String,
    pub direction: String,
    pub amount_rial: i64,
    pub entry_currency: String,
    pub method: Option<String>,
    pub reference: Option<String>,
    pub related_payment_id: Option<String>,
    pub paid_at: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct PaymentRecord {
    pub id: String,
    pub order_id: String,
    pub direction: String,
    pub amount_rial: i64,
    pub entry_currency: String,
    pub method: Option<String>,
    pub reference: Option<String>,
    pub related_payment_id: Option<String>,
    pub paid_at: String,
    pub created_at: String,
}

fn validate_status(value:&str)->Result<String,RepoError>{
    match value {"draft"|"quoted"|"confirmed"|"in_production"|"ready"|"completed"|"cancelled"=>Ok(value.to_string()),_=>Err(RepoError::Validation("Unsupported order status".into()))}
}
fn valid_status_transition(from:&str,to:&str)->bool{
    if from==to{return true;}
    match from{
        "draft"=>matches!(to,"quoted"|"confirmed"|"cancelled"),
        "quoted"=>matches!(to,"draft"|"confirmed"|"cancelled"),
        "confirmed"=>matches!(to,"in_production"|"cancelled"),
        "in_production"=>matches!(to,"ready"|"cancelled"),
        "ready"=>matches!(to,"completed"|"in_production"),
        "completed"|"cancelled"=>false,
        _=>false
    }
}
fn validate_order(mut input:OrderInput)->Result<OrderInput,RepoError>{
    input.order_number=input.order_number.trim().to_string();
    if input.order_number.is_empty()||input.order_number.len()>64{return Err(RepoError::Validation("Order number must contain 1–64 characters".into()));}
    input.status=validate_status(&input.status)?;
    input.customer_id=input.customer_id.map(|v|validate_id(&v)).transpose()?;
    input.notes=clean_optional(input.notes,"Order notes",4000)?;
    if input.items.is_empty()||input.items.len()>500{return Err(RepoError::Validation("An order must contain 1–500 items".into()));}
    for item in &mut input.items{
        item.description=item.description.trim().to_string();
        if item.description.is_empty()||item.description.len()>500{return Err(RepoError::Validation("Order item description must contain 1–500 characters".into()));}
        if item.quantity_milli<=0||item.unit_price_rial<0||item.additional_cost_rial<0||
           item.material_cost_rial.is_some_and(|v|v<0)||item.cutting_length_mm.is_some_and(|v|v<0)||
           item.engraving_time_ms.is_some_and(|v|v<0)||item.cutting_rate_rial_per_meter.is_some_and(|v|v<0)||
           item.engraving_rate_rial_per_minute.is_some_and(|v|v<0){
            return Err(RepoError::Validation("Order quantities, prices, lengths, times, and costs must be non-negative (quantity must be positive)".into()));
        }
        item.product_id=item.product_id.as_ref().map(|v|validate_id(v)).transpose()?;
        let _=item.unit_price_rial.checked_mul(item.quantity_milli).ok_or_else(||RepoError::Validation("Order line total overflows supported integer range".into()))?;
    }
    Ok(input)
}
fn validate_payment(mut input:PaymentInput)->Result<PaymentInput,RepoError>{
    input.order_id=validate_id(&input.order_id)?;
    if input.direction!="receipt"&&input.direction!="refund"{return Err(RepoError::Validation("Payment direction must be receipt or refund".into()));}
    if input.amount_rial<=0{return Err(RepoError::Validation("Payment amount must be greater than zero".into()));}
    if input.entry_currency!="IRT"&&input.entry_currency!="IRR"{return Err(RepoError::Validation("Entry currency must be IRT or IRR".into()));}
    input.method=clean_optional(input.method,"Payment method",60)?;
    input.reference=clean_optional(input.reference,"Payment reference",120)?;
    input.related_payment_id=input.related_payment_id.map(|v|validate_id(&v)).transpose()?;
    if (input.direction=="refund")!=input.related_payment_id.is_some(){return Err(RepoError::Validation("Refunds require a related receipt; receipts cannot have one".into()));}
    input.paid_at=clean_optional(input.paid_at,"Payment date",40)?;
    Ok(input)
}
fn insert_order_items(tx:&rusqlite::Transaction<'_>,order_id:&str,items:&[OrderItemInput])->Result<(),RepoError>{
    for item in items{
        let product_id=if let Some(pid)=&item.product_id{
            tx.query_row("SELECT id FROM products WHERE id=?1 AND archived_at IS NULL",params![pid],|r|r.get::<_,String>(0))
                .optional().map_err(|e|RepoError::Storage(format!("Validate order product failed: {e}")))?
                .ok_or_else(||RepoError::Validation(format!("Active product '{}' does not exist",pid)))?;
            Some(pid.clone())
        }else{None};
        let line_total=item.unit_price_rial.checked_mul(item.quantity_milli)
            .and_then(|v|v.checked_add(500)).map(|v|v/1000)
            .ok_or_else(||RepoError::Validation("Order line total overflow".into()))?;
        tx.execute(
            "INSERT INTO order_items(id,order_id,product_id,description_snapshot,quantity_milli,unit_price_rial,line_total_rial,material_cost_rial,cutting_length_mm,engraving_time_ms,cutting_rate_rial_per_meter,engraving_rate_rial_per_minute,additional_cost_rial,created_at)
             VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13,strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
            params![Uuid::now_v7().to_string(),order_id,product_id,item.description,item.quantity_milli,item.unit_price_rial,line_total,item.material_cost_rial,item.cutting_length_mm,item.engraving_time_ms,item.cutting_rate_rial_per_meter,item.engraving_rate_rial_per_minute,item.additional_cost_rial]
        ).map_err(|e|RepoError::Storage(format!("Insert order item failed: {e}")))?;
    }
    Ok(())
}
fn query_order(conn:&rusqlite::Connection,id:&str)->Result<Option<OrderRecord>,RepoError>{
    let header=conn.query_row("SELECT id,order_number,customer_id,status,notes,created_at,updated_at,archived_at FROM orders WHERE id=?1",params![id],
        |r|Ok((r.get::<_,String>(0)?,r.get::<_,String>(1)?,r.get::<_,Option<String>>(2)?,r.get::<_,String>(3)?,r.get::<_,Option<String>>(4)?,r.get::<_,String>(5)?,r.get::<_,String>(6)?,r.get::<_,Option<String>>(7)?))
    ).optional().map_err(|e|RepoError::Storage(format!("Read order failed: {e}")))?;
    let Some((id,order_number,customer_id,status,notes,created_at,updated_at,archived_at))=header else{return Ok(None)};
    let mut stmt=conn.prepare("SELECT id,order_id,product_id,description_snapshot,quantity_milli,unit_price_rial,line_total_rial,material_cost_rial,cutting_length_mm,engraving_time_ms,cutting_rate_rial_per_meter,engraving_rate_rial_per_minute,additional_cost_rial FROM order_items WHERE order_id=?1 ORDER BY rowid")
        .map_err(|e|RepoError::Storage(format!("Prepare order items failed: {e}")))?;
    let items=stmt.query_map(params![id],map_order_item).map_err(|e|RepoError::Storage(format!("Query order items failed: {e}")))?
        .map(|r|r.map_err(|e|RepoError::Storage(format!("Read order item failed: {e}")))).collect::<Result<Vec<_>,_>>()?;
    let total_rial=items.iter().try_fold(0i64,|sum,item|sum.checked_add(item.line_total_rial))
        .ok_or_else(||RepoError::Storage("Order total overflow".into()))?;
    let paid_rial:i64=conn.query_row("SELECT COALESCE(SUM(CASE direction WHEN 'receipt' THEN amount_rial ELSE -amount_rial END),0) FROM payments WHERE order_id=?1",params![id],|r|r.get(0))
        .map_err(|e|RepoError::Storage(format!("Calculate order balance failed: {e}")))?;
    let balance_rial=total_rial.checked_sub(paid_rial).ok_or_else(||RepoError::Storage("Order balance overflow".into()))?;
    Ok(Some(OrderRecord{id,order_number,customer_id,status,notes,created_at,updated_at,archived_at,items,total_rial,paid_rial,balance_rial}))
}
fn map_order_item(r:&rusqlite::Row<'_>)->rusqlite::Result<OrderItemRecord>{
    Ok(OrderItemRecord{id:r.get(0)?,order_id:r.get(1)?,product_id:r.get(2)?,description_snapshot:r.get(3)?,quantity_milli:r.get(4)?,unit_price_rial:r.get(5)?,line_total_rial:r.get(6)?,material_cost_rial:r.get(7)?,cutting_length_mm:r.get(8)?,engraving_time_ms:r.get(9)?,cutting_rate_rial_per_meter:r.get(10)?,engraving_rate_rial_per_minute:r.get(11)?,additional_cost_rial:r.get(12)?})
}
fn query_payment(conn:&rusqlite::Connection,id:&str)->Result<Option<PaymentRecord>,RepoError>{
    conn.query_row("SELECT id,order_id,direction,amount_rial,entry_currency,method,reference,related_payment_id,paid_at,created_at FROM payments WHERE id=?1",params![id],map_payment)
        .optional().map_err(|e|RepoError::Storage(format!("Read payment failed: {e}")))
}
fn map_payment(r:&rusqlite::Row<'_>)->rusqlite::Result<PaymentRecord>{
    Ok(PaymentRecord{id:r.get(0)?,order_id:r.get(1)?,direction:r.get(2)?,amount_rial:r.get(3)?,entry_currency:r.get(4)?,method:r.get(5)?,reference:r.get(6)?,related_payment_id:r.get(7)?,paid_at:r.get(8)?,created_at:r.get(9)?})
}
