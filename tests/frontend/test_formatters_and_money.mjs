import assert from 'node:assert/strict';
import {
  formatDisplayDate,
  formatEngNumber,
  formatUiNumber,
  toPersianDigits,
} from '../../src/lib/formatters.ts';
import {
  applyBpsHalfUp,
  formatMoneyDisplay,
  parseStrictInteger,
  rialToExactTomanString,
  roundRialToWholeToman,
  tomanToRial,
} from '../../src/lib/money.ts';

// Digit policy checks
assert.equal(toPersianDigits('1405/10/06'), '۱۴۰۵/۱۰/۰۶');
assert.equal(formatUiNumber(2450000), '۲,۴۵۰,۰۰۰');
assert.equal(formatEngNumber(22.5, 1), '22.5');
assert.equal(formatEngNumber(900, 1), '900');

// Calendar checks (Jalali default & Gregorian optional)
const sampleDate = new Date('2026-12-27T10:00:00Z');
const jalali = formatDisplayDate(sampleDate, 'jalali');
const greg = formatDisplayDate(sampleDate, 'gregorian');
assert.ok(jalali.includes('۱۴۰۵'), `Expected Jalali year ۱۴۰۵, got ${jalali}`);
assert.ok(greg.includes('۲۰۲۶'), `Expected Gregorian year ۲۰۲۶, got ${greg}`);

// Strict integer parsing (reject floats!)
assert.equal(parseStrictInteger('12,345'), 12345n);
assert.equal(parseStrictInteger('۱۲٬۳۴۵'), 12345n);
assert.equal(parseStrictInteger('-12345'), -12345n);
assert.equal(parseStrictInteger('123.45'), null);
assert.equal(parseStrictInteger(''), null);

// Lossless Toman -> Rial
assert.equal(tomanToRial(2450000n), 24500000n);

// Exact Rial -> Toman decimal string (zero float drift)
assert.equal(rialToExactTomanString(12345n), '1234.5');
assert.equal(rialToExactTomanString(-12345n), '-1234.5');
assert.equal(rialToExactTomanString(24500000n), '2450000');

// Symmetric ROUND_HALF_UP whole-Toman rounding & delta reconciliation
const r1 = roundRialToWholeToman(12345n);
assert.equal(r1.roundedToman, 1235n);
assert.equal(r1.roundingAdjustmentRial, 5n);
assert.equal(r1.rawRial + r1.roundingAdjustmentRial, r1.roundedRial);

const r2 = roundRialToWholeToman(12344n);
assert.equal(r2.roundedToman, 1234n);
assert.equal(r2.roundingAdjustmentRial, -4n);
assert.equal(r2.rawRial + r2.roundingAdjustmentRial, r2.roundedRial);

const r3 = roundRialToWholeToman(-12345n);
assert.equal(r3.roundedToman, -1235n);
assert.equal(r3.roundingAdjustmentRial, -5n);
assert.equal(r3.rawRial + r3.roundingAdjustmentRial, r3.roundedRial);

// Exact basis-point math (10.00% of 10,005 Toman = 1,000.5 Toman = 10,005 Rial)
assert.equal(applyBpsHalfUp(tomanToRial(10005n), 1000n), 10005n);

// Formatted display strings
assert.equal(formatMoneyDisplay(12345n, 'IRR'), '۱۲,۳۴۵ ریال');
assert.equal(formatMoneyDisplay(12345n, 'IRT'), '۱,۲۳۴.۵ تومان');
assert.equal(formatMoneyDisplay(24500000n, 'IRT'), '۲,۴۵۰,۰۰۰ تومان');

console.log('Frontend formatter & BigInt money tests passed: all assertions succeeded.');
