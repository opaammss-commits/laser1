import {
  AlertTriangle,
  ArrowDownToLine,
  FileUp,
  Info,
  Layers3,
  RotateCw,
  Ruler,
  Settings2,
} from 'lucide-react';

const disabledControlClass =
  'mt-1.5 w-full rounded-lg border border-slate-200 bg-slate-100 px-3 py-2.5 text-sm text-slate-500 outline-none dark:border-[#2b3442] dark:bg-[#171d27] dark:text-[#7f8b9e] disabled:cursor-not-allowed';

const panelClass =
  'rounded-2xl border border-slate-200 bg-white p-5 dark:border-[#222834] dark:bg-[#11151c]';

export function NestingView() {
  return (
    <section className="space-y-6" dir="rtl">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-amber-600 dark:text-amber-400">ابزارهای تولید</p>
          <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-[#edf0f5]">
            چیدمان قطعات (Nesting)
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500 dark:text-[#8b96aa]">
            چیدمان چندصفحه‌ای فایل‌های DXF، کنترل پرت ورق و آماده‌سازی خروجی جداگانه برای هر ورق.
          </p>
        </div>
        <span className="inline-flex items-center gap-2 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-700 dark:text-amber-300">
          <AlertTriangle className="h-4 w-4" />
          موتور چیدمان متصل نیست
        </span>
      </header>

      <div className="flex items-start gap-3 rounded-xl border border-amber-500/25 bg-amber-500/5 p-4" role="status">
        <Info className="mt-0.5 h-5 w-5 shrink-0 text-amber-600 dark:text-amber-400" />
        <div>
          <p className="text-sm font-semibold text-slate-800 dark:text-[#edf0f5]">
            این صفحه فعلاً در حالت آماده‌سازی است
          </p>
          <p className="mt-1 text-sm leading-6 text-slate-600 dark:text-[#a5b0c2]">
            تنظیمات زیر برای طراحی و بررسی رابط نمایش داده می‌شوند؛ تا زمان اتصال موتور واقعی،
            ورود فایل، محاسبه چیدمان، اعتبارسنجی و خروجی غیرفعال‌اند. هیچ نتیجه یا فایل ساختگی تولید نمی‌شود.
          </p>
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.15fr)_minmax(340px,0.85fr)]">
        <div className="space-y-5">
          <section className={panelClass} aria-labelledby="nesting-import-title">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 id="nesting-import-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">
                  فایل‌های ورودی
                </h2>
                <p className="mt-1 text-xs text-slate-500 dark:text-[#8b96aa]">
                  امکان انتخاب چند فایل DXF در نسخه متصل
                </p>
              </div>
              <FileUp className="h-5 w-5 text-slate-400" />
            </div>
            <div className="mt-4 flex min-h-36 flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50/70 px-4 py-6 text-center dark:border-[#343d4b] dark:bg-[#171d27]">
              <FileUp className="h-7 w-7 text-slate-400 dark:text-[#77849a]" />
              <p className="mt-3 text-sm font-medium text-slate-700 dark:text-[#c5ccda]">
                هنوز فایلی انتخاب نشده است
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-[#7f8b9e]">
                فرمت مورد انتظار: DXF
              </p>
              <button
                type="button"
                disabled
                className="mt-4 inline-flex cursor-not-allowed items-center gap-2 rounded-lg bg-amber-600/40 px-4 py-2 text-xs font-semibold text-white/80"
                aria-describedby="nesting-disabled-note"
              >
                <FileUp className="h-4 w-4" />
                انتخاب فایل‌ها
              </button>
            </div>
          </section>

          <section className={panelClass} aria-labelledby="nesting-settings-title">
            <div className="flex items-center gap-2">
              <Settings2 className="h-5 w-5 text-slate-400" />
              <h2 id="nesting-settings-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">
                تنظیمات چیدمان
              </h2>
            </div>

            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <label className="text-xs font-medium text-slate-600 dark:text-[#a5b0c2]">
                عرض ورق (میلی‌متر)
                <input className={disabledControlClass} type="number" value="600" disabled readOnly />
              </label>
              <label className="text-xs font-medium text-slate-600 dark:text-[#a5b0c2]">
                طول ورق (میلی‌متر)
                <input className={disabledControlClass} type="number" value="900" disabled readOnly />
              </label>
              <label className="text-xs font-medium text-slate-600 dark:text-[#a5b0c2]">
                فاصله بین قطعات (میلی‌متر)
                <input className={disabledControlClass} type="number" value="0.1" disabled readOnly />
              </label>
              <label className="text-xs font-medium text-slate-600 dark:text-[#a5b0c2]">
                حاشیه ورق (میلی‌متر)
                <input className={disabledControlClass} type="number" value="1" disabled readOnly />
              </label>
              <label className="text-xs font-medium text-slate-600 dark:text-[#a5b0c2] sm:col-span-2">
                روش چرخش قطعات
                <select className={disabledControlClass} value="configurable" disabled>
                  <option value="configurable">قابل تنظیم در زمان اتصال موتور</option>
                </select>
              </label>
            </div>
            <p className="mt-3 text-xs leading-5 text-slate-500 dark:text-[#7f8b9e]">
              تغییر تنظیمات پس از فعال‌شدن موتور، فقط در اجرای چیدمان بعدی اعمال خواهد شد.
            </p>
          </section>
        </div>

        <div className="space-y-5">
          <section className={panelClass} aria-labelledby="nesting-preview-title">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 id="nesting-preview-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">
                  پیش‌نمایش چیدمان
                </h2>
                <p className="mt-1 text-xs text-slate-500 dark:text-[#8b96aa]">
                  بهترین چیدمان معتبر پس از بهینه‌سازی
                </p>
              </div>
              <Layers3 className="h-5 w-5 text-slate-400" />
            </div>
            <div className="mt-4 flex aspect-[4/3] flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-[linear-gradient(90deg,rgba(148,163,184,0.08)_1px,transparent_1px),linear-gradient(rgba(148,163,184,0.08)_1px,transparent_1px)] bg-[size:18px_18px] dark:border-[#343d4b] dark:bg-[#171d27]">
              <Layers3 className="h-8 w-8 text-slate-400 dark:text-[#77849a]" />
              <p className="mt-3 text-sm font-medium text-slate-600 dark:text-[#a5b0c2]">
                پیش‌نمایشی برای نمایش وجود ندارد
              </p>
              <p className="mt-1 text-xs text-slate-400 dark:text-[#718096]">
                ابتدا موتور و فایل‌های ورودی باید در دسترس باشند.
              </p>
            </div>
            <div className="mt-4 grid grid-cols-3 gap-2">
              {[
                ['تعداد ورق', '—'],
                ['تعداد قطعه', '—'],
                ['پرت مواد', '—'],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg bg-slate-50 p-3 text-center dark:bg-[#171d27]">
                  <p className="text-[11px] text-slate-500 dark:text-[#7f8b9e]">{label}</p>
                  <p className="mt-1 text-base font-semibold tabular-nums text-slate-400">{value}</p>
                </div>
              ))}
            </div>
          </section>

          <section className={panelClass} aria-labelledby="nesting-actions-title">
            <div className="flex items-center gap-2">
              <Ruler className="h-5 w-5 text-slate-400" />
              <h2 id="nesting-actions-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">
                بهینه‌سازی و خروجی
              </h2>
            </div>
            <div className="mt-4 space-y-3">
              <div className="flex items-center gap-3 rounded-lg bg-slate-50 p-3 dark:bg-[#171d27]">
                <RotateCw className="h-4 w-4 text-slate-400" />
                <div>
                  <p className="text-sm font-medium text-slate-700 dark:text-[#c5ccda]">وضعیت بهینه‌سازی</p>
                  <p className="mt-0.5 text-xs text-slate-500 dark:text-[#7f8b9e]">در انتظار اتصال موتور</p>
                </div>
              </div>
              <button type="button" disabled className="flex w-full cursor-not-allowed items-center justify-center gap-2 rounded-lg bg-amber-600/40 px-4 py-2.5 text-sm font-semibold text-white/80">
                <RotateCw className="h-4 w-4" />
                شروع چیدمان
              </button>
              <button type="button" disabled className="flex w-full cursor-not-allowed items-center justify-center gap-2 rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-400 dark:border-[#2b3442]">
                <ArrowDownToLine className="h-4 w-4" />
                خروجی DXF هر ورق
              </button>
            </div>
          </section>
        </div>
      </div>
      <p id="nesting-disabled-note" className="text-xs text-slate-400 dark:text-[#718096]">
        همه کنترل‌ها تا زمان ارائه و اتصال قرارداد واقعی موتور غیرفعال هستند.
      </p>
    </section>
  );
}
