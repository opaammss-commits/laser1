# ADR-006 — Business Data Model Foundation

- Status: Accepted for the initial business-domain persistence layer
- Scope: Customers, orders, materials, inventory movements, payments, and report inputs
- Database: Existing local SQLite database at `%LOCALAPPDATA%\\LaserCalc\\db\\lasercalc.sqlite3`

## Decision

Extend the existing SQLite schema additively with migrations v2, v3 and v4. Do not create a second database, a second repository implementation, or a parallel financial arithmetic layer.

All persisted monetary values use signed 64-bit integer Rial, matching the existing Rust `MoneyAmount` core and ADR-001. Quantities use integer milli-units to avoid floating-point storage. Dates are stored as ISO-8601 text.

## Tables

| Table | Responsibility |
|---|---|
| `customers` | Customer contact details and archive state; active phone numbers are unique |
| `materials` | Material catalogue, stock unit, thickness and reorder threshold |
| `orders` / `order_items` | Order lifecycle, immutable line descriptions and price/cost snapshots |\n| `order_item_materials` | Per-line material requirements with material name, stock unit, quantity and unit-cost snapshots; links order lines to inventory consumption |
| `inventory_movements` | Append-only stock deltas; current stock is derived from their sum |
| `payments` | Unified cash movement ledger; `direction='in'` is receipt and categorized `direction='out'` rows are cash outflows |

## Order material snapshots (migration v3)

- `order_item_materials` records the materials required by each order line. The required quantity is the total quantity for that order line, stored in milli-units.
- Material name, stock unit and unit cost are snapshotted when the requirement is recorded, so later catalogue edits do not rewrite historical order costing.
- The material foreign key is restrictive; order-line deletion cascades its requirement rows. Inventory movements remain the authoritative stock ledger.
- Completing an order must aggregate its requirements by material and append consumption movements in the same SQLite transaction as the status transition. Insufficient stock must roll back the entire completion; a completed order must not be consumed twice.
- Archiving a customer or material hides it from active catalogue lists but does not invalidate previously accepted orders. Existing order/customer and order/material snapshots remain readable; an accepted order may still complete against its snapshotted material requirement if sufficient stock remains.

## Reporting rules

- Do not persist calculated stock, paid totals, outstanding balances, or profit/loss totals as independently editable values.
- Current stock is the sum of `inventory_movements.quantity_delta_milli` for a material.
- Order receipts are the sum of incoming payments linked to that order; the remaining balance is derived from order total minus receipts.
- Cash flow is derived from payments by direction and date.
- Profit/loss reports must be derived from completed order revenue, captured cost snapshots, and categorized outgoing payments. Do not count incoming customer payments as revenue a second time.
- Operating expenses exclude the explicit `material_purchase` category because material consumption cost is already included in order cost snapshots; this prevents counting material cost twice. Unclassified legacy outflows remain visible in total cash outflows but are excluded from operating-expense/net-profit calculations until categorized.
- Any future accounting-grade accrual, tax, refund, or reconciliation requirements should extend this model through a reviewed migration rather than adding duplicate expense/payment stores.

## Safety and migration

Migrations v2 and v3 run inside the existing migration transaction and does not rewrite or reseed `bootstrap_config`. Existing v1 data remains in place. Foreign keys, check constraints, parameterized queries, and integer monetary columns remain mandatory. The migration is intentionally additive; no destructive table or column changes are included.

## Repository invariants implemented so far

- Customer CRUD is exposed through the existing repository and Tauri command boundary. Archiving is soft-delete; active phone numbers remain unique.
- Order creation/listing, server-generated daily order numbers, item price snapshots, validated lifecycle transitions and order-linked partial payments are implemented through the same repository/Tauri boundary. Subtotals, discounts, tax, totals, paid amounts and balances use integer Rial; quantity uses integer milli-units.
- Order lines can snapshot material requirements. Transitioning an order from `in_progress` to `completed` consumes the required stock by appending inventory ledger rows in the same SQLite transaction as the status change. Insufficient stock aborts the entire completion; the transition cannot be replayed after completion.
- Incoming payments are append-only and cannot exceed the remaining order balance. Paid totals and outstanding balances are derived from the payment ledger, not stored as independently editable totals.
- Material CRUD is exposed through the same repository and Tauri boundary. Archiving deactivates a material without deleting its stock history.
- Material stock is returned as a derived sum of movement deltas; no duplicated stock column is maintained.
- Inventory movements are append-only through the repository API. Purchases and returns must increase stock, consumption must decrease it, and adjustments may move either way.
- A movement is rejected if its resulting stock would be negative. Quantities use integer milli-units and costs use integer Rial.
- Once a material has inventory history, its stock unit cannot be changed, preventing historical quantities from being reinterpreted.

## Follow-up implementation

Operational order and payment APIs now exist in the repository and Tauri command boundary. The UI should be connected in a separate focused change using typed adapters; it must not reintroduce mock data. Reports should use read-only aggregate queries and must not maintain duplicate totals.


## Cash outflow categories (migration v4)

- The existing `payments.category` field is used; no parallel expense ledger is introduced.
- `record_cash_outflow` appends a direction=`out` payment with no order link and a required category. `list_cash_outflows` returns the same ledger rows.
- Categories are free-form labels up to 60 characters so the workshop can use its own vocabulary. The reserved category `material_purchase` identifies stock purchases and is excluded from operating expenses to avoid double-counting against consumed-material cost snapshots.
- Financial summary exposes total cash outflows, categorized operating expenses, and derived net profit. No calculated totals are persisted.
