import { CloudOff, ShieldCheck } from 'lucide-react';

export function DenavandConnectionView() {
  return (
    <section className="space-y-6" dir="rtl">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-amber-600 dark:text-amber-400">ارتباط با فروشگاه آنلاین</p>
          <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-[#edf0f5]">اتصال به DENAVAND</h1>
          <p className="mt-2 text-sm text-slate-500 dark:text-[#8b96aa]">مدیریت اتصال دستگاه و همگام‌سازی اطلاعات کارگاه با فروشگاه</p>
        </div>
        <span className="inline-flex items-center gap-2 rounded-full border border-slate-300 bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-600 dark:border-[#343d4b] dark:bg-[#1a202b] dark:text-[#a5b0c2]">
          <CloudOff className="h-4 w-4" />
          قطع اتصال
        </span>
      </header>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-[#222834] dark:bg-[#11151c]">
        <div className="flex items-start gap-4">
          <div className="rounded-xl bg-slate-100 p-3 text-slate-600 dark:bg-[#1a202b] dark:text-[#a5b0c2]">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div className="min-w-0">
            <h2 className="font-semibold text-slate-900 dark:text-[#edf0f5]">سرویس اتصال هنوز پیکربندی نشده است</h2>
            <p className="mt-2 max-w-3xl text-sm leading-7 text-slate-600 dark:text-[#a5b0c2]">
              تا زمان آماده‌شدن API و قرارداد احراز هویت DENAVAND، اتصال و همگام‌سازی غیرفعال می‌ماند. این صفحه وضعیت موفقیت یا داده ساختگی نشان نمی‌دهد.
            </p>
          </div>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {[
          ['تنظیمات اتصال', 'نشانی سایت، کد جفت‌سازی و مدیریت اعتبارنامه‌ها'],
          ['وضعیت دستگاه', 'هویت دستگاه، مجوز دسترسی و سلامت ارتباط'],
          ['سفارش‌ها', 'دریافت سفارش‌ها و ارسال وضعیت تولید'],
          ['محصولات و موجودی', 'همگام‌سازی اطلاعات محصول و موجودی کارگاه'],
          ['گزارش‌های مالی', 'انتقال گزارش‌ها بدون تغییر قیمت فروش سایت'],
          ['سوابق و خطاها', 'تاریخچه همگام‌سازی، جزئیات خطا و تلاش مجدد'],
        ].map(([title, description]) => (
          <article key={title} className="rounded-xl border border-slate-200 bg-white p-4 dark:border-[#222834] dark:bg-[#11151c]">
            <h3 className="text-sm font-semibold text-slate-800 dark:text-[#edf0f5]">{title}</h3>
            <p className="mt-2 text-sm leading-6 text-slate-500 dark:text-[#8b96aa]">{description}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
