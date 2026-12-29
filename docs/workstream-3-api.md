# Workstream 3 — Tauri API reference

All commands are registered in the existing Tauri invoke handler. They return typed Rust records serialized to JSON. Errors are returned as strings; validation failures do not silently coerce values.

## Money and quantities

- All persisted monetary fields named `*_rial` are integer Rial values.
- `entry_currency` preserves whether the operator entered IRT (Toman) or IRR (Rial); it does not change the storage unit of a `*_rial` field. Convert entered Toman to Rial before passing a `*_rial` value.
- Quantities use milli-units: 1,000 = one material/order unit.
- Cutting length is millimetres; engraving duration is milliseconds.
- All price arithmetic is integer-only with checked overflow and half-up rounding.

## Customers and products

- `create_customer(input)`, `get_customer(id)`, `list_customers(include_archived)`, `update_customer(id,input)`, `archive_customer(id)`
- `create_product(input)`, `get_product(id)`, `list_products(include_archived)`, `update_product(id,input)`, `archive_product(id)`

Archiving preserves historical order references. Customers with a non-zero outstanding balance or credit cannot be archived. Only draft, quoted, or cancelled orders without payment history can be archived; active sales must remain visible in customer balances and financial reports. Physical deletion is intentionally not exposed for referenced records.

## Orders and payments

- `create_order(input)`, `get_order(id)`, `list_orders(customer_id,status)`, `update_order(id,input)`, `transition_order_status(id,status)`, `archive_order(id)`
- `record_payment(input)`, `list_payments(order_id)`

Order item description, unit price, quantity, material cost, rates, and additional cost are snapshots. An order with payments cannot have its line items replaced. Refunds must reference a receipt on the same order and cumulative refunds cannot exceed that receipt. Payment and its financial-ledger entry are written in one SQLite transaction. Cancelled orders reject all new receipts and refunds. Paid amount and balance are derived from receipt/refund records.

Allowed order states: `draft`, `quoted`, `confirmed`, `in_production`, `ready`, `completed`, `cancelled`. Transitions are validated by the repository. Cancelling an order with recorded receipts is blocked until those receipts have been fully refunded, so cancellation cannot silently remove a customer credit from balance reports.

## Materials and inventory

- `create_material(input)`, `update_material(id,input)`, `list_materials()`, `set_material_active(id,active)`
- `record_inventory_movement(input)`, `list_inventory_movements(material_id)`

Movement types: `receipt`, `consumption`, `adjustment`, `reversal`. Quantity deltas are append-only; receipts must be positive, consumption negative, and the current stock cannot fall below zero. If a movement references an order item whose product specifies a material, the movement material must match that product material. Material list records include derived `stock_milli` and `is_low_stock`.

## Manual pricing

- `set_pricing_rate(input)`, `list_pricing_rates()`, `calculate_manual_price(input)`

Cutting uses Rial per metre; engraving uses Rial per minute. The estimator uses input millimetres and milliseconds, plus material and additional costs. It refuses to estimate a non-zero operation when the corresponding rate is missing or disabled. Optional markup is expressed in basis points (10,000 = 100%).

## Finance and reports

- `record_financial_transaction(input)`, `list_financial_transactions()`, `financial_summary()`
- `create_order_cost(input)`, `list_order_costs(order_id)`
- `customer_balances()`, `profit_loss_report()`, `profit_loss_report_for_period(range)`
- `financial_summary_for_period(range)`

Date-range commands accept `ReportDateRange { from_utc, to_utc }` using strict UTC `YYYY-MM-DDTHH:MM:SSZ`; the start is inclusive and the end is exclusive. Sales and order-linked costs are grouped by order creation time; standalone expenses use `occurred_at`; receipts/refunds use payment time. Omitting either bound leaves that side open. The no-argument summary/report commands remain all-time views. Order payments/refunds automatically create linked ledger rows; do not separately record the same payment as another income/expense. The profit report separates order direct costs from the cash-flow net. Cash net includes payment receipts/refunds plus standalone manually recorded income and expenses; payment-linked ledger entries are not double-counted. Direct order-item costs include saved material and additional costs plus cutting/engraving costs recalculated from the item's saved length/time and saved per-unit rates using integer half-up rounding; a non-zero operation without its saved rate makes the profit report return a validation error rather than understate costs. Customer balances and sales in profit reports include confirmed, in-production, ready, and completed orders; draft and quoted orders are excluded, as are cancelled or archived orders. Balances are derived from eligible order totals and payment records.

## Current limitations

- Report ranges use UTC timestamps with second precision; convert local business dates to UTC before calling the commands.
- Automatic inventory consumption on order completion is not enabled; stock movements are explicit operator actions.
- Direct-cost calculation is explicit: the manual estimate command calculates cutting/engraving/material/additional costs, while order cost rows are recorded separately. It does not automatically post a quote as an order or consume inventory.
- There is no management UI in this workstream; these are backend contracts for the UI workstream to consume.
