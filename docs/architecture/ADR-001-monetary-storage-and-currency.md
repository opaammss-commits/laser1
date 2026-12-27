# ADR-001: Internal Monetary Storage, Conversion & Rounding Convention

- **Status:** Approved for Phase 0
- **Owner:** Rust Desktop Core (`apps/desktop/src-tauri/src/money/`)

## Decision

1. **Canonical Internal Storage Unit: Signed 64-bit Integer Rial (`i64`)**
   - Every monetary field persisted in SQLite stores:
     - `<field>_rial_i64 INTEGER` (nullable where user configuration is required — never populated with invented defaults)
     - `<field>_entry_currency TEXT NOT NULL DEFAULT 'IRT'` (`'IRT'` = Toman, `'IRR'` = Rial)
   - Rationale: `1 Toman (IRT) = 10 Rial (IRR)` exactly. Storing integer **Rial** preserves lossless precision for both whole-Toman amounts (multiples of `10`) and odd-Rial amounts (e.g., official tax lines or supplier invoices ending in `1..9`).
   - Range: `±9,223,372,036,854,775,807` Rial (`±922,337,203,685,477,580` Toman). All arithmetic uses checked operations (`checked_add`, `checked_sub`, `checked_mul`, `checked_div`) returning explicit overflow errors.

2. **Strict Ban on Floating-Point Financial Math**
   - IEEE 754 `f32`/`f64` (Rust), `float` (Python), and floating JS `number` math are **prohibited** for any monetary amount, rate, tax, discount, margin, or balance calculation.
   - Python **never** receives pricing tables or calculates financial results.
   - Percentages (tax, margin, waste, discount) are represented in integer **basis points (`bps`, `100.00% = 10,000 bps`)** or `rust_decimal::Decimal` (128-bit base-10 fixed-point).
   - TypeScript formats and validates integer strings using **`BigInt`** only; authoritative totals always originate from Rust.

3. **Exact Conversion Rules**
   - **Toman → Rial (`IRT -> IRR`)**: `rial = toman * 10` (lossless, checked integer multiplication).
   - **Rial → Toman (`IRR -> IRT`) for display**:
     - If `rial % 10 == 0`: exact integer Toman (`rial / 10`).
     - If `rial % 10 != 0`:
       - **Lossless display mode (default for ledgers/audit):** decimal string derived strictly from integer division & remainder (`quotient + "." + abs_remainder`, e.g., `12345` Rial → `1,234.5 تومان`) or direct Rial display (`12,345 ریال`).
       - **Whole-Toman rounding mode (explicit opt-in for quote rounding):** symmetric `ROUND_HALF_UP` (half away from zero).
         - Example: `12,345 IRR` → `1,235 IRT` (`12,350 IRR`, `rounded_delta_rial_i64 = +5`).
         - Example: `12,344 IRR` → `1,234 IRT` (`12,340 IRR`, `rounded_delta_rial_i64 = -4`).
         - Example: `-12,345 IRR` → `-1,235 IRT` (`-12,350 IRR`, `rounded_delta_rial_i64 = -5`).

4. **Percentage / Ratio Multiplication Rounding Rule**
   - Formula: `result_rial = round_half_up_div(amount_rial * numerator_i128, denominator_i128)`.
   - All intermediate products widen to `i128` to prevent intermediate overflow.
   - Rounding deltas (e.g., whole-Toman invoice rounding) must be persisted separately (`rounding_adjustment_rial_i64`) so P&L and order ledgers reconcile to the **exact single Rial**.

5. **Unconfigured Prices**
   - Missing rates and material prices are stored as SQL `NULL` and represented as `Option<MoneyAmount>` (`None`) in Rust. No default market prices are ever invented.
