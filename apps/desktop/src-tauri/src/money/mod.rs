//! Authoritative integer Rial monetary arithmetic (ADR-001).
//!
//! ZERO floating-point arithmetic is permitted in financial calculations.
//! Canonical internal storage unit: signed 64-bit integer Rial (`i64`).
//!   1 Toman (IRT) = 10 Rial (IRR) exactly.

use serde::{Deserialize, Serialize};
use thiserror::Error;

pub const RIAL_PER_TOMAN: i64 = 10;
pub const BPS_DENOMINATOR: i128 = 10_000;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "UPPERCASE")]
pub enum CurrencyCode {
    /// Toman (default user entry and quote display currency)
    Irt,
    /// Rial (canonical internal integer storage unit & optional display)
    Irr,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Error)]
pub enum MoneyError {
    #[error("Integer overflow during monetary calculation")]
    Overflow,
    #[error("Division by zero in monetary calculation")]
    DivisionByZero,
    #[error("Invalid integer monetary string: {0}")]
    ParseError(&'static str),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct MoneyAmount {
    pub amount_rial_i64: i64,
    pub entry_currency: CurrencyCode,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct WholeTomanRoundingResult {
    pub raw_rial_i64: i64,
    pub rounded_toman_i64: i64,
    pub rounded_rial_i64: i64,
    pub rounding_adjustment_rial_i64: i64,
}

impl MoneyAmount {
    /// Construct losslessly from whole Toman (`IRT`).
    pub fn from_toman(toman: i64) -> Result<Self, MoneyError> {
        let rial = toman.checked_mul(RIAL_PER_TOMAN).ok_or(MoneyError::Overflow)?;
        Ok(Self {
            amount_rial_i64: rial,
            entry_currency: CurrencyCode::Irt,
        })
    }

    /// Construct losslessly from integer Rial (`IRR`).
    pub fn from_rial(rial: i64) -> Self {
        Self {
            amount_rial_i64: rial,
            entry_currency: CurrencyCode::Irr,
        }
    }

    pub fn checked_add(self, other: Self) -> Result<Self, MoneyError> {
        let sum = self
            .amount_rial_i64
            .checked_add(other.amount_rial_i64)
            .ok_or(MoneyError::Overflow)?;
        Ok(Self {
            amount_rial_i64: sum,
            entry_currency: self.entry_currency,
        })
    }

    pub fn checked_sub(self, other: Self) -> Result<Self, MoneyError> {
        let diff = self
            .amount_rial_i64
            .checked_sub(other.amount_rial_i64)
            .ok_or(MoneyError::Overflow)?;
        Ok(Self {
            amount_rial_i64: diff,
            entry_currency: self.entry_currency,
        })
    }

    /// Multiply by an exact basis-point rate (`10_000 bps = 100.00%`) using symmetric ROUND_HALF_UP.
    pub fn apply_bps_half_up(self, bps: i64) -> Result<Self, MoneyError> {
        let numerator = (self.amount_rial_i64 as i128)
            .checked_mul(bps as i128)
            .ok_or(MoneyError::Overflow)?;
        let rounded = round_half_up_div(numerator, BPS_DENOMINATOR)?;
        Ok(Self {
            amount_rial_i64: rounded,
            entry_currency: self.entry_currency,
        })
    }

    /// Non-destructive exact Toman string (e.g. `12345` Rial -> `"1234.5"`), zero float usage.
    pub fn to_exact_toman_string(self) -> String {
        let neg = self.amount_rial_i64 < 0;
        let abs = (self.amount_rial_i64 as i128).unsigned_abs();
        let whole = abs / (RIAL_PER_TOMAN as u128);
        let frac = abs % (RIAL_PER_TOMAN as u128);
        let sign = if neg { "-" } else { "" };
        if frac == 0 {
            format!("{sign}{whole}")
        } else {
            format!("{sign}{whole}.{frac}")
        }
    }

    /// Opt-in whole-Toman rounding using symmetric ROUND_HALF_UP, preserving exact reconciliation delta.
    pub fn round_to_whole_toman(self) -> Result<WholeTomanRoundingResult, MoneyError> {
        let rounded_toman = round_half_up_div(self.amount_rial_i64 as i128, RIAL_PER_TOMAN as i128)?;
        let rounded_rial = rounded_toman
            .checked_mul(RIAL_PER_TOMAN)
            .ok_or(MoneyError::Overflow)?;
        let delta = rounded_rial
            .checked_sub(self.amount_rial_i64)
            .ok_or(MoneyError::Overflow)?;
        Ok(WholeTomanRoundingResult {
            raw_rial_i64: self.amount_rial_i64,
            rounded_toman_i64: rounded_toman,
            rounded_rial_i64: rounded_rial,
            rounding_adjustment_rial_i64: delta,
        })
    }
}

/// Symmetric ROUND_HALF_UP integer division (half away from zero).
pub fn round_half_up_div(numerator: i128, denominator: i128) -> Result<i64, MoneyError> {
    if denominator == 0 {
        return Err(MoneyError::DivisionByZero);
    }
    let negative = (numerator < 0) ^ (denominator < 0);
    let abs_num = numerator.unsigned_abs();
    let abs_den = denominator.unsigned_abs();
    let quotient = abs_num / abs_den;
    let remainder = abs_num % abs_den;
    let rounded_abs = if remainder * 2 >= abs_den {
        quotient + 1
    } else {
        quotient
    };
    let signed = if negative {
        -(rounded_abs as i128)
    } else {
        rounded_abs as i128
    };
    i64::try_from(signed).map_err(|_| MoneyError::Overflow)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn toman_to_rial_is_lossless() {
        let m = MoneyAmount::from_toman(2_450_000).unwrap();
        assert_eq!(m.amount_rial_i64, 24_500_000);
        assert_eq!(m.to_exact_toman_string(), "2450000");
    }

    #[test]
    fn odd_rial_exact_string_and_half_up_rounding() {
        let m1 = MoneyAmount::from_rial(12_345);
        assert_eq!(m1.to_exact_toman_string(), "1234.5");
        let r1 = m1.round_to_whole_toman().unwrap();
        assert_eq!(r1.rounded_toman_i64, 1_235);
        assert_eq!(r1.rounding_adjustment_rial_i64, 5);

        let m2 = MoneyAmount::from_rial(12_344);
        let r2 = m2.round_to_whole_toman().unwrap();
        assert_eq!(r2.rounded_toman_i64, 1_234);
        assert_eq!(r2.rounding_adjustment_rial_i64, -4);

        let m3 = MoneyAmount::from_rial(-12_345);
        assert_eq!(m3.to_exact_toman_string(), "-1234.5");
        let r3 = m3.round_to_whole_toman().unwrap();
        assert_eq!(r3.rounded_toman_i64, -1_235);
        assert_eq!(r3.rounding_adjustment_rial_i64, -5);
    }

    #[test]
    fn basis_point_vat_calculation_has_no_float_drift() {
        let subtotal = MoneyAmount::from_toman(10_005).unwrap(); // 100,050 Rial
        let vat = subtotal.apply_bps_half_up(1_000).unwrap(); // 10.00%
        assert_eq!(vat.amount_rial_i64, 10_005); // 1,000.5 Toman exact
        assert_eq!(vat.to_exact_toman_string(), "1000.5");
    }

    #[test]
    fn overflow_is_explicitly_rejected() {
        assert_eq!(MoneyAmount::from_toman(i64::MAX), Err(MoneyError::Overflow));
    }
}
