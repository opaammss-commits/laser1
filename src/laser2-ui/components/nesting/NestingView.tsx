import { Layers, ShieldAlert } from 'lucide-react';

export function NestingView() {
  return (
    <section className="space-y-6" dir="rtl">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-amber-600 dark:text-amber-400">ابزارهای تولید</p>
          <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-[#edf0f5]">چیدمان قطعات (Nesting)</h1>
          <p className="mt-2 text-sm text-slate-500 dark:text-[#8b96aa]">چیدمان چندصفحه‌ای فایل‌های DXF و آماده‌سازی خروجی برش</p>
        </div>
        <span className="inline-flex items-center gap-2 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-700 dark:text-amber-300">
          <ShieldAlert className="h-4 w-4" />
          موتور هنوز متصل نیست
        </span>
      </header>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-[#222834] dark:bg-[#11151c]">
        <div className="flex items-start gap-4">
          <div className="rounded-xl bg-amber-500/10 p-3 text-amber-600 dark:text-amber-400">
            <Layers className="h-6 w-6" />
          </div>
          <div className="min-w-0">
            <h2 className="font-semibold text-slate-900 dark:text-[#edf0f5]">موتور Nesting V2 در دسترس نیست</h2>
            <p className="mt-2 max-w-3xl text-sm leading-7 text-slate-600 dark:text-[#a5b0c2]">
              این بخش تا زمان اتصال موتور واقعی چیدمان غیرفعال است. هنوز هیچ فایلی پردازش نمی‌شود و هیچ چیدمان یا خروجی ساختگی نمایش داده نخواهد شد.
            </p>
          </div>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {[
          ['ورودی DXF', 'ورود چند فایل و تحلیل هندسه قطعات'],
          ['تنظیمات ورق', 'ابعاد پیش‌فرض ۶۰۰ × ۹۰۰ میلی‌متر و حاشیه قابل تنظیم'],
          ['فاصله و چرخش', 'فاصله پیش‌فرض ۰٫۱ میلی‌متر و چرخش آزاد یا ۹۰ درجه‌ای'],
          ['بهینه‌سازی چندصفحه‌ای', 'بهبود پیوسته تعداد ورق‌ها و پرت مواد'],
          ['پیش‌نمایش زنده', 'نمایش بهترین چیدمان معتبر و آمار مصرف ورق'],
          ['اعتبارسنجی و خروجی', 'بررسی نهایی و خروجی DXF جداگانه برای هر ورق'],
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
