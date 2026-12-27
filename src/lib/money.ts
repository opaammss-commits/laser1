/**
 * Display & verification helper mirroring Rust `apps/desktop/src-tauri/src/money/mod.rs` (ADR-001).
 *
 * IMPORTANT: Rust is the single authoritative source for all production financial math.
 * This module uses strictly BigInt integer arithmetic (ZERO floating-point math).
 */
import { groupIntegerString, toPersianDigits, type CurrencyMode } from './formatters.ts';

export const RIAL_PER_TOMAN = 10n;
export const BPS_DENOMINATOR = 10000n;

export interface WholeTomanRounding {
  rawRial: bigint;
  roundedToman: bigint;
  roundedRial: bigint;
  roundingAdjustmentRial: bigint;
}

/** Parse a clean integer string (accepting Latin or Persian digits, optional leading minus). */
export function parseStrictInteger(raw: string): bigint | null {
  const normalized = raw
    .trim()
    .replace(/[۰-۹]/g, (ch) => String(ch.charCodeAt(0) - 0x06f0))
    .replace(/[٠-٩]/g, (ch) => String(ch.charCodeAt(0) - 0x0660))
    .replace(/[,_\s٬،]/g, '');
  if (!/^-?\d+$/.test(normalized)) return null;
  try {
    return BigInt(normalized);
  } catch {
    return null;
  }
}

/** Symmetric ROUND_HALF_UP integer division (half away from zero). */
export function roundHalfUpDiv(numerator: bigint, denominator: bigint): bigint {
  if (denominator === 0n) {
    throw new RangeError('Division by zero');
  }
  const negative = (numerator < 0n) !== (denominator < 0n);
  const absNum = numerator < 0n ? -numerator : numerator;
  const absDen = denominator < 0n ? -denominator : denominator;
  const quotient = absNum / absDen;
  const remainder = absNum % absDen;
  const roundedAbs = remainder * 2n >= absDen ? quotient + 1n : quotient;
  return negative ? -roundedAbs : roundedAbs;
}

/** Lossless Toman -> Rial conversion (`1 IRT = 10 IRR`). */
export function tomanToRial(toman: bigint): bigint {
  return toman * RIAL_PER_TOMAN;
}

/** Lossless decimal Toman string derived purely from integer division & remainder (no floats). */
export function rialToExactTomanString(rial: bigint): string {
  const negative = rial < 0n;
  const abs = negative ? -rial : rial;
  const whole = abs / RIAL_PER_TOMAN;
  const frac = abs % RIAL_PER_TOMAN;
  const sign = negative ? '-' : '';
  return frac === 0n ? `${sign}${whole}` : `${sign}${whole}.${frac}`;
}

/** Opt-in symmetric ROUND_HALF_UP conversion from Rial to whole Toman with exact delta. */
export function roundRialToWholeToman(rial: bigint): WholeTomanRounding {
  const roundedToman = roundHalfUpDiv(rial, RIAL_PER_TOMAN);
  const roundedRial = roundedToman * RIAL_PER_TOMAN;
  const roundingAdjustmentRial = roundedRial - rial;
  return {
    rawRial: rial,
    roundedToman,
    roundedRial,
    roundingAdjustmentRial,
  };
}

/** Apply exact basis-point percentage (`10_000 bps = 100.00%`) with symmetric ROUND_HALF_UP. */
export function applyBpsHalfUp(rial: bigint, bps: bigint): bigint {
  return roundHalfUpDiv(rial * bps, BPS_DENOMINATOR);
}

/** Format canonical integer Rial for UI display in Toman (exact) or Rial. */
export function formatMoneyDisplay(rial: bigint, currency: CurrencyMode): string {
  if (currency === 'IRR') {
    return `${toPersianDigits(groupIntegerString(rial.toString()))} ریال`;
  }
  const exact = rialToExactTomanString(rial);
  const [whole, frac] = exact.split('.');
  const formatted = frac ? `${groupIntegerString(whole)}.${frac}` : groupIntegerString(whole);
  return `${toPersianDigits(formatted)} تومان`;
}
