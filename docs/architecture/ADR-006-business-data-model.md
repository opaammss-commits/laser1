# ADR-006 — Business Data Model Foundation

- Status: Accepted for the initial business-domain persistence layer
- Scope: Customers, orders, materials, inventory movements, payments, and report inputs
- Database: Existing local SQLite database at `%LOCALAPPDATA%\\LaserCalc\\db\\lasercalc.sqlite3`

## Decision

Extend the existing SQLite schema additively with migration v2. Do not create a second database, a second repository implementation, or a parallel financial arithmetic layer.

All persisted monetary values use signed 64-bit integer Rial, matching the existing Rust `MoneyAmount` core and ADR-001. Quantities use integer milli-units to avoid floating-point storage. Dates are stored as ISO-8601 text.

## Tables

| Table | Responsibility |
|---|---|
| `customers` | Customer contact details and archive state; active phone numbers are unique |
| `materials` | Material catalogue, stock unit, thickness and reorder threshold |
| `orders` / `order_items` | Order lifecycle, immutable line descriptions and price/cost snapshots |
| `inventory_movements` | Append-only stock deltas; current stock is derived from their sum |
| `payments` | Unified cash movement ledger; `direction='in'` is receipt and `direction='out'` is expense/outflow |

## Reporting rules

- Do not persist calculated stock, paid totals, outstanding balances, or profit/loss totals as independently editable values.
- Current stock is the sum of `inventory_movements.quantity_delta_milli` for a material.
- Order receipts are the sum of incoming payments linked to that order; the remaining balance is derived from order total minus receipts.
- Cash flow is derived from payments by direction and date.
- Profit/loss reports must be derived from completed order revenue, captured cost snapshots, and categorized outgoing payments. Do not count incoming customer payments as revenue a second time.
- Any future accounting-grade accrual, tax, refund, or reconciliation requirements should extend this model through a reviewed migration rather than adding duplicate expense/payment stores.

## Safety and migration

Migration v2 runs inside the existing migration transaction and does not rewrite or reseed `bootstrap_config`. Existing v1 data remains in place. Foreign keys, check constraints, parameterized queries, and integer monetary columns remain mandatory. The migration is intentionally additive; no destructive table or column changes are included.

## Repository invariants implemented so far

- Customer CRUD is exposed through the existing repository and Tauri command boundary. Archiving is soft-delete; active phone numbers remain unique.
- Material CRUD is exposed through the same repository and Tauri boundary. Archiving deactivates a material without deleting its stock history.
- Material stock is returned as a derived sum of movement deltas; no duplicated stock column is maintained.
- Inventory movements are append-only through the repository API. Purchases and returns must increase stock, consumption must decrease it, and adjustments may move either way.
- A movement is rejected if its resulting stock would be negative. Quantities use integer milli-units and costs use integer Rial.
- Once a material has inventory history, its stock unit cannot be changed, preventing historical quantities from being reinterpreted.

## Follow-up implementation

Order CRUD, payment operations, and UI screens should be added in separate focused changes on top of this schema. Every write that changes an order and its inventory/payment effects must be transactional. Reports should use read-only aggregate queries and must not maintain duplicate totals.
