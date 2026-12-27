import { useMemo, useState } from 'react';
import {
  applyBpsHalfUp,
  formatMoneyDisplay,
  parseStrictInteger,
  rialToExactTomanString,
  roundRialToWholeToman,
  tomanToRial,
} from '../lib/money';
import { formatUiNumber, type CurrencyMode } from '../lib/formatters';

interface MoneyVerifierViewProps {
  currencyMode: CurrencyMode;
}

export function MoneyVerifierView({ currencyMode }: MoneyVerifierViewProps) {
  const [rawInput, setRawInput] = useState('12345');
  const [inputUnit, setInputUnit] = useState<CurrencyMode>('IRR');
  const [taxBpsInput, setTaxBpsInput] = useState('1000'); // 10.00%

  const parsed = useMemo(() => {
    const intVal = parseStrictInteger(rawInput);
    const bpsVal = parseStrictInteger(taxBpsInput);
    if (intVal === null || bpsVal === null) return null;
    const rial = inputUnit === 'IRT' ? tomanToRial(intVal) : intVal;
    const rounding = roundRialToWholeToman(rial);
    const taxRial = applyBpsHalfUp(rial, bpsVal);
    const totalRial = rial + taxRial;
    return {
      rial,
      bpsVal,
      rounding,
      exactToman: rialToExactTomanString(rial),
      taxRial,
      totalRial,
    };
  }, [rawInput, inputUnit, taxBpsInput]);

  return (
    <div className="space-y-6">
      <div className="border-b border-slate-200 pb-5 dark:border-slate-800">
        <p className="text-xs text-slate-500 dark:text-slate-400">
          ADR-001 · نمایش هم‌ارز با موتور مالی Rust (<span className="font-eng">i64</span>)
        </p>
        <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
          آزمایشگر تبدیل دقیق تومان و ریال
        </h1>
        <p className="mt-1 text-sm leading-7 text-slate-600 dark:text-slate-400">
          این صفحه صرفاً رفتار دقیق محاسبات عدد صحیح (<span className="font-eng">BigInt</span>) را
          که با ماژول مرجع Rust یکسان است بررسی می‌کند. هیچ محاسبه اعشاری شناوری به کار نرفته است.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">ورودی آزمون</h2>

          <div className="space-y-2">
            <label htmlFor="money-input" className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              مبلغ صحیح
            </label>
            <input
              id="money-input"
              type="text"
              inputMode="numeric"
              value={rawInput}
              onChange={(e) => setRawInput(e.target.value)}
              className="font-eng w-full rounded-lg border border-slate-300 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 focus:border-orange-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
          </div>

          <div className="space-y-2">
            <span className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              واحد ورودی
            </span>
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-950">
              {(['IRT', 'IRR'] as const).map((unit) => (
                <button
                  key={unit}
                  type="button"
                  onClick={() => setInputUnit(unit)}
                  className={`rounded-md px-4 py-1.5 text-xs font-medium transition-colors ${
                    inputUnit === unit
                      ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100'
                  }`}
                >
                  {unit === 'IRT' ? 'تومان (IRT)' : 'ریال (IRR)'}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <label htmlFor="bps-input" className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              نرخ آزمایشی مالیات بر حسب <span className="font-eng">basis points</span> (<span className="font-eng">1000 = 10.00%</span>)
            </label>
            <input
              id="bps-input"
              type="text"
              inputMode="numeric"
              value={taxBpsInput}
              onChange={(e) => setTaxBpsInput(e.target.value)}
              className="font-eng w-full rounded-lg border border-slate-300 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 focus:border-orange-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
          </div>

          <div className="flex flex-wrap gap-2 pt-1">
            {[
              { label: '۱۲٬۳۴۵ ریال', val: '12345', unit: 'IRR' as const },
              { label: '۱۲٬۳۴۴ ریال', val: '12344', unit: 'IRR' as const },
              { label: '-۱۲٬۳۴۵ ریال', val: '-12345', unit: 'IRR' as const },
              { label: '۲٬۴۵۰٬۰۰۰ تومان', val: '2450000', unit: 'IRT' as const },
            ].map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => {
                  setRawInput(preset.val);
                  setInputUnit(preset.unit);
                }}
                className="rounded-md border border-slate-200 px-3 py-1.5 text-xs text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="border-b border-slate-200 px-6 py-4 dark:border-slate-800">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              نتیجه دقیق ذخیره‌سازی و نمایش
            </h2>
          </div>

          {!parsed ? (
            <div className="p-6 text-sm text-amber-700 dark:text-amber-400">
              لطفاً فقط عدد صحیح (بدون ممیز اعشاری) وارد کنید.
            </div>
          ) : (
            <dl className="divide-y divide-slate-200 text-sm dark:divide-slate-800">
              <div className="flex items-center justify-between gap-4 px-6 py-3.5">
                <dt className="text-slate-600 dark:text-slate-400">ذخیره‌سازی داخلی (ریال صحیح)</dt>
                <dd className="font-eng font-medium text-slate-900 dark:text-slate-100">
                  {parsed.rial.toString()} IRR
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4 px-6 py-3.5">
                <dt className="text-slate-600 dark:text-slate-400">نمایش فعال رابط ({currencyMode})</dt>
                <dd className="num-fa font-semibold text-slate-900 dark:text-slate-100">
                  {formatMoneyDisplay(parsed.rial, currencyMode)}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4 px-6 py-3.5">
                <dt className="text-slate-600 dark:text-slate-400">معادل دقیق تومان (بدون گردسازی)</dt>
                <dd className="font-eng text-slate-900 dark:text-slate-100">{parsed.exactToman} IRT</dd>
              </div>
              <div className="flex items-center justify-between gap-4 px-6 py-3.5">
                <dt className="text-slate-600 dark:text-slate-400">گردسازی اختیاری ROUND_HALF_UP</dt>
                <dd className="num-fa text-slate-900 dark:text-slate-100">
                  {formatUiNumber(parsed.rounding.roundedToman)} تومان
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4 px-6 py-3.5">
                <dt className="text-slate-600 dark:text-slate-400">اختلاف ثبت‌شده گردسازی (ریال)</dt>
                <dd className="font-eng text-slate-900 dark:text-slate-100">
                  {parsed.rounding.roundingAdjustmentRial >= 0 ? '+' : ''}
                  {parsed.rounding.roundingAdjustmentRial.toString()} IRR
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4 px-6 py-3.5">
                <dt className="text-slate-600 dark:text-slate-400">مالیات دقیق محاسبه‌شده</dt>
                <dd className="num-fa text-slate-900 dark:text-slate-100">
                  {formatMoneyDisplay(parsed.taxRial, currencyMode)}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4 bg-slate-50 px-6 py-4 dark:bg-slate-950/60">
                <dt className="font-medium text-slate-900 dark:text-slate-100">جمع کل دقیق</dt>
                <dd className="num-fa text-base font-bold text-orange-600 dark:text-orange-400">
                  {formatMoneyDisplay(parsed.totalRial, currencyMode)}
                </dd>
              </div>
            </dl>
          )}
        </div>
      </div>
    </div>
  );
}
