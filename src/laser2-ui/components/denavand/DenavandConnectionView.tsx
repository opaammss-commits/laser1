import {
  Activity,
  AlertCircle,
  ArrowDownToLine,
  ArrowUpFromLine,
  CloudOff,
  History,
  Link2,
  RefreshCw,
  ShieldCheck,
  Smartphone,
} from 'lucide-react';

const panelClass =
  'rounded-2xl border border-slate-200 bg-white p-5 dark:border-[#222834] dark:bg-[#11151c]';

const disabledInputClass =
  'mt-1.5 w-full rounded-lg border border-slate-200 bg-slate-100 px-3 py-2.5 text-sm text-slate-500 outline-none dark:border-[#2b3442] dark:bg-[#171d27] dark:text-[#7f8b9e] disabled:cursor-not-allowed';

const syncItems = [
  {
    title: 'سفارش‌ها',
    detail: 'دریافت سفارش‌های جدید و ارسال وضعیت تولید',
    direction: 'دریافت و ارسال',
    icon: ArrowDownToLine,
  },
  {
    title: 'محصولات و موجودی',
    detail: 'همگام‌سازی مشخصات محصول و موجودی قابل ارائه',
    direction: 'دریافت و ارسال',
    icon: ArrowUpFromLine,
  },
  {
    title: 'گزارش‌های مالی',
    detail: 'ارسال گزارش‌های مالی کارگاه برای مشاهده در پنل',
    direction: 'ارسال به فروشگاه',
    icon: Activity,
  },
];

export function DenavandConnectionView() {
  return (
    <section className="space-y-6" dir="rtl">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-amber-600 dark:text-amber-400">ارتباط با فروشگاه آنلاین</p>
          <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-[#edf0f5]">
            اتصال به DENAVAND
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500 dark:text-[#8b96aa]">
            مدیریت جفت‌سازی دستگاه، دسترسی‌ها و همگام‌سازی داده‌های کارگاه با فروشگاه.
          </p>
        </div>
        <span className="inline-flex items-center gap-2 rounded-full border border-slate-300 bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-600 dark:border-[#343d4b] dark:bg-[#1a202b] dark:text-[#a5b0c2]">
          <CloudOff className="h-4 w-4" />
          متصل نیست
        </span>
      </header>

      <div className="flex items-start gap-3 rounded-xl border border-slate-300 bg-slate-50 p-4 dark:border-[#343d4b] dark:bg-[#171d27]" role="status">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-slate-500 dark:text-[#a5b0c2]" />
        <div>
          <p className="text-sm font-semibold text-slate-800 dark:text-[#edf0f5]">
            سرویس اتصال هنوز پیکربندی نشده است
          </p>
          <p className="mt-1 text-sm leading-6 text-slate-600 dark:text-[#a5b0c2]">
            API، روش جفت‌سازی و مجوزهای ارتباطی هنوز به این رابط متصل نشده‌اند.
            به همین دلیل همه عملیات اتصال و همگام‌سازی غیرفعال است و هیچ موفقیت یا سابقه ساختگی نمایش داده نمی‌شود.
          </p>
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(280px,0.75fr)]">
        <section className={panelClass} aria-labelledby="denavand-connection-settings">
          <div className="flex items-center gap-2">
            <Link2 className="h-5 w-5 text-slate-400" />
            <h2 id="denavand-connection-settings" className="font-semibold text-slate-900 dark:text-[#edf0f5]">
              تنظیمات اتصال
            </h2>
          </div>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="text-xs font-medium text-slate-600 dark:text-[#a5b0c2] sm:col-span-2">
              نشانی فروشگاه DENAVAND
              <input
                className={disabledInputClass}
                type="url"
                placeholder="پس از تعیین نشانی سرویس وارد می‌شود"
                disabled
              />
            </label>
            <label className="text-xs font-medium text-slate-600 dark:text-[#a5b0c2] sm:col-span-2">
              کد جفت‌سازی دستگاه
              <input
                className={disabledInputClass}
                type="text"
                placeholder="کد جفت‌سازی از پنل مدیریت دریافت می‌شود"
                disabled
              />
            </label>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" disabled className="cursor-not-allowed rounded-lg bg-amber-600/40 px-4 py-2.5 text-sm font-semibold text-white/80">
              اتصال دستگاه
            </button>
            <button type="button" disabled className="cursor-not-allowed rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-400 dark:border-[#2b3442]">
              قطع اتصال
            </button>
          </div>
        </section>

        <section className={panelClass} aria-labelledby="denavand-device-status">
          <div className="flex items-center gap-2">
            <Smartphone className="h-5 w-5 text-slate-400" />
            <h2 id="denavand-device-status" className="font-semibold text-slate-900 dark:text-[#edf0f5]">
              وضعیت دستگاه
            </h2>
          </div>
          <dl className="mt-4 space-y-3">
            {[
              ['شناسه دستگاه', 'ثبت نشده'],
              ['وضعیت مجوز', 'نامشخص'],
              ['سلامت ارتباط', 'در دسترس نیست'],
              ['آخرین ارتباط', '—'],
            ].map(([label, value]) => (
              <div key={label} className="flex items-center justify-between gap-3 border-b border-slate-100 pb-3 last:border-0 last:pb-0 dark:border-[#222834]">
                <dt className="text-xs text-slate-500 dark:text-[#8b96aa]">{label}</dt>
                <dd className="text-xs font-medium text-slate-400">{value}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-4 flex items-center gap-2 rounded-lg bg-slate-50 p-3 text-xs text-slate-500 dark:bg-[#171d27] dark:text-[#8b96aa]">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            دستگاهی برای این حساب جفت نشده است.
          </div>
        </section>
      </div>

      <section className={panelClass} aria-labelledby="denavand-sync-title">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 id="denavand-sync-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">
              مدیریت همگام‌سازی
            </h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-[#8b96aa]">
              انتخاب حوزه‌های همگام‌سازی پس از فعال‌شدن سرویس
            </p>
          </div>
          <button type="button" disabled className="inline-flex cursor-not-allowed items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-400 dark:border-[#2b3442]">
            <RefreshCw className="h-4 w-4" />
            همگام‌سازی همه
          </button>
        </div>
        <div className="mt-4 divide-y divide-slate-100 dark:divide-[#222834]">
          {syncItems.map((item) => {
            const Icon = item.icon;
            return (
              <div key={item.title} className="flex flex-wrap items-center justify-between gap-3 py-4 first:pt-0 last:pb-0">
                <div className="flex min-w-0 items-start gap-3">
                  <span className="rounded-lg bg-slate-100 p-2 text-slate-500 dark:bg-[#1a202b] dark:text-[#8b96aa]">
                    <Icon className="h-4 w-4" />
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-800 dark:text-[#edf0f5]">{item.title}</p>
                    <p className="mt-1 text-xs leading-5 text-slate-500 dark:text-[#8b96aa]">{item.detail}</p>
                    <p className="mt-1 text-[11px] text-slate-400">{item.direction} · غیرفعال</p>
                  </div>
                </div>
                <button type="button" disabled className="cursor-not-allowed rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-400 dark:border-[#2b3442]">
                  همگام‌سازی
                </button>
              </div>
            );
          })}
        </div>
      </section>

      <div className="grid gap-5 md:grid-cols-2">
        <section className={panelClass} aria-labelledby="denavand-history-title">
          <div className="flex items-center gap-2">
            <History className="h-5 w-5 text-slate-400" />
            <h2 id="denavand-history-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">
              تاریخچه همگام‌سازی
            </h2>
          </div>
          <div className="mt-4 rounded-xl bg-slate-50 px-4 py-6 text-center dark:bg-[#171d27]">
            <History className="mx-auto h-6 w-6 text-slate-400" />
            <p className="mt-2 text-sm font-medium text-slate-600 dark:text-[#a5b0c2]">
              هنوز سابقه‌ای ثبت نشده است
            </p>
            <p className="mt-1 text-xs text-slate-400">
              پس از راه‌اندازی سرویس، رویدادهای واقعی اینجا نمایش داده می‌شوند.
            </p>
          </div>
        </section>

        <section className={panelClass} aria-labelledby="denavand-errors-title">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-5 w-5 text-slate-400" />
            <h2 id="denavand-errors-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">
              خطاها و تلاش مجدد
            </h2>
          </div>
          <div className="mt-4 rounded-xl bg-slate-50 px-4 py-6 text-center dark:bg-[#171d27]">
            <AlertCircle className="mx-auto h-6 w-6 text-slate-400" />
            <p className="mt-2 text-sm font-medium text-slate-600 dark:text-[#a5b0c2]">
              داده‌ای برای بررسی وجود ندارد
            </p>
            <p className="mt-1 text-xs text-slate-400">
              نمایش خطا و تلاش مجدد پس از اتصال واقعی فعال می‌شود.
            </p>
            <button type="button" disabled className="mt-3 inline-flex cursor-not-allowed items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-400 dark:border-[#2b3442]">
              <RefreshCw className="h-3.5 w-3.5" />
              تلاش مجدد
            </button>
          </div>
        </section>
      </div>
    </section>
  );
}
