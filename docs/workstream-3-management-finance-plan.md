# Workstream 3 — Management & Financial Systems

## Scope and guardrails

This workstream owns customer, product, order, inventory, financial, and manual-pricing domain capabilities. It does not own the DXF engine, automatic nesting, or UI redesign. The existing React/Tauri application architecture and SQLite persistence layer remain authoritative. Financial values are stored as signed integer Rial and all financial calculations must use checked integer arithmetic / basis points in Rust; no floating-point financial math is permitted. User-entered rates and material prices remain nullable until configured.

All changes are isolated to `feature/workstream-3-management-finance`. Do not modify `main`, merge a PR, or change unrelated product behavior without explicit authorization.

## Baseline audit (main: `0cb774bd5e7d561a0aeb98cfeab175d48430de04`)

- Tauri 2 desktop shell with Rust commands and a Python sidecar.
- `SqliteLocalRepository` is the persistence implementation at `<DataRoot>/db/lasercalc.sqlite3`.
- SQLite migration framework currently has schema version 1 and creates only `schema_migrations` and `bootstrap_config`.
- Repository abstraction currently exposes only bootstrap configuration operations.
- Tauri invoke handler currently exposes bootstrap, money conversion, and sidecar status commands.
- Existing monetary ADR requires integer Rial storage, preserves original entry currency, uses basis points for percentages, and forbids floating-point financial calculations.
- No customer, product, order, payment, inventory, expense, income, pricing-rule, or financial-report domain tables / commands / tests are present in the inspected main tree.
- Existing tests cover bootstrap persistence, migration metadata, corruption handling, and zero floating-point columns in the current two tables. They do not cover business CRUD or financial workflows.
- The frontend currently contains Phase 0 overview, benchmark, money verifier, and settings views. No management UI is in scope for this workstream.

## Implementation checklist

### A. Persistence and domain foundations
- [x] Define domain invariants, IDs, timestamps, soft-delete behavior, and validation rules.
- [x] Add additive, transactional SQLite migrations without dropping or rewriting existing records.
- [x] Add normalized customer, product, material, order, order-item, payment, inventory movement, financial transaction, pricing configuration, and order-cost structures.
- [x] Add indexes, foreign keys, CHECK constraints, and deletion/update policies.
- [x] Add repository-level transaction helpers and typed domain errors.

### B. Customer and product management
- [x] Customer create/read/update/archive operations.
- [x] Product create/read/update/archive operations with specifications, material references, and nullable manual prices.
- [x] Customer/product CRUD validation and persistence/reopen tests.

### C. Orders and payments
- [x] Create/edit orders and line items with immutable price snapshots (edits blocked after payments).
- [x] Order status transitions with explicit allowed-state validation.
- [x] Record payments and refunds with source receipt, same-order, cumulative refund-limit validation, and a linked financial ledger entry.
- [x] Derive paid amount and outstanding balance from payment records; never store independently editable duplicate balances.
- [x] Test refund limits, payment-linked ledger consistency, paid-order line immutability, and customer associations.

### D. Inventory
- [x] Material catalog and stock unit definitions, including updates and archive/deactivate.
- [x] Record receipts, adjustments, consumption, and reversals as append-only movements.
- [x] Derive on-hand quantity from movements.
- [x] Low-stock thresholds and query support.
- [x] Prevent stock from going negative.

### E. Finance and pricing
- [x] Record income and expenses with exact integer-Rial values; order payments/refunds auto-write linked ledger entries.
- [x] Record explicit order costs and calculate gross profit from stored order-cost snapshots.
- [x] Calculate cutting / engraving / material / additional costs and markup in the manual price estimator using configured rates (posting an estimate into an order remains an explicit operator action).
- [x] Calculate gross profit and cash net from order and ledger snapshots.
- [x] Configure cutting / engraving rates and material unit costs manually; additional expenses are recorded as explicit transactions/order costs.
- [x] Use integer Rial and checked arithmetic for order and report totals; percentage rules not yet required by current scope.
- [x] Add customer-balance, income/expense, and profit/loss report queries with inclusive-start / exclusive-end UTC date filters.

### F. Integration and verification
- [x] Expose typed Tauri invoke commands / integration contracts for the existing UI to consume.
- [x] Document command names, payloads, validation errors, transaction behavior, and date-range semantics.
- [x] Add unit and SQLite integration tests for CRUD, date-range reports, and key business workflows.
- [ ] Run Rust formatting, Clippy, Rust tests, existing frontend/contract tests, and CI.
- [ ] Review schema integrity, foreign keys, migration upgrade behavior, and preservation of existing v1 records.
- [ ] Publish a completion report with branch / PR / commit hashes, test evidence, and limitations.

## Proposed implementation order

1. Schema and repository foundations.
2. Customers and products.
3. Orders, line items, and payment ledger.
4. Materials and inventory movement ledger.
5. Expenses, income, manual pricing, and reports.
6. Tauri integration contracts, documentation, and end-to-end verification.

## Design rules

- Preserve the existing v1 bootstrap configuration and all existing records.
- Prefer additive schema migrations and explicit archival over destructive deletes for referenced business records.
- Use SQLite foreign keys and transactions for every multi-row business operation.
- Use stable opaque IDs (UUID) and UTC ISO-8601 timestamps.
- Store money as integer Rial; store user entry currency separately where relevant.
- Store quantities in documented fixed-point integer base units (never floating point); define unit scale per material.
- Store order-line description, unit price, material cost, and applied rate snapshots so historical orders do not change when a product or pricing rule is edited later.
- Derive customer balances and financial reports from ledger records; avoid independently mutable totals.
- Never fabricate market prices or default workshop rates.
- Keep the existing UI unchanged; expose documented backend commands for later UI integration.
