export type CalendarMode = 'jalali' | 'gregorian';
export type CurrencyMode = 'IRT' | 'IRR';
export type ThemeMode = 'dark' | 'light';

const PERSIAN_DIGITS = ['۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹'];

/** Convert ASCII digits to Persian digits for general UI, prose, dates, and currency. */
export function toPersianDigits(input: string | number | bigint): string {
  return String(input).replace(/\d/g, (d) => PERSIAN_DIGITS[Number(d)]);
}

/** Group integer decimal string with commas without converting to floating-point Number. */
export function groupIntegerString(intStr: string): string {
  const negative = intStr.startsWith('-');
  const digits = negative ? intStr.slice(1) : intStr;
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return negative ? `-${grouped}` : grouped;
}

/** Format general UI integers with Persian digits and thousands separator. */
export function formatUiNumber(value: number | bigint | string): string {
  return toPersianDigits(groupIntegerString(String(value)));
}

/** Format engineering values (dimensions, speeds, power, DPI, coordinates) in strict Latin digits. */
export function formatEngNumber(value: number, fractionDigits = 1): string {
  return value.toFixed(fractionDigits).replace(/\.0$/, '');
}

/** Format UTC Date into Jalali (default) or Gregorian display using Intl (offline-capable). */
export function formatDisplayDate(date: Date, mode: CalendarMode): string {
  try {
    const locale = mode === 'jalali' ? 'fa-IR-u-ca-persian' : 'fa-IR-u-ca-gregory';
    return new Intl.DateTimeFormat(locale, {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(date);
  } catch {
    return toPersianDigits(date.toISOString().slice(0, 10));
  }
}
