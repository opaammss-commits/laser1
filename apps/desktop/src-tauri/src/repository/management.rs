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
            let changed=conn.execute(
                "UPDATE customers SET archived_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                 WHERE id=?1 AND archived_at IS NULL", params![id]
            ).map_err(|e| RepoError::Storage(format!("Archive customer failed: {e}")))?;
            if changed==0 { return Err(RepoError::NotFound("Active customer not found".into())); }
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
