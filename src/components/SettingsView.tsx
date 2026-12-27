import type { CalendarMode, CurrencyMode, ThemeMode } from '../lib/formatters';

interface SettingsViewProps {
  theme: ThemeMode;
  onThemeChange: (t: ThemeMode) => void;
  calendarMode: CalendarMode;
  onCalendarChange: (c: CalendarMode) => void;
  currencyMode: CurrencyMode;
  onCurrencyChange: (c: CurrencyMode) => void;
}

interface StoragePathRow {
  role: string;
  path: string;
  status: string;
}

const DATA_PATHS: StoragePathRow[] = [
  {
    role: 'فایل‌های اجرایی برنامه و پردازشگر پایتون (پیکربندی فقط‌خواندنی)',
    path: '%LOCALAPPDATA%\\Programs\\LaserCalc\\',
    status: 'پیکربندی NSIS (آزمون عدم نوشتن در VM ویندوز انجام نشده)',
  },
  {
    role: 'پایگاه داده SQLite کاربر',
    path: '%LOCALAPPDATA%\\LaserCalc\\db\\lasercalc.sqlite3',
    status: 'پیاده‌سازی‌شده (تنظیمات پایه؛ پشتیبان مسیر: %USERPROFILE%\\AppData\\Local\\)',
  },
  {
    role: 'پوشه فایل‌های طراحی واردشده (Vault)',
    path: '%LOCALAPPDATA%\\LaserCalc\\vault\\',
    status: 'پیاده‌سازی نشده (فقط پوشه ساخته می‌شود)',
  },
  {
    role: 'پوشه خروجی‌های PDF و DXF',
    path: '%LOCALAPPDATA%\\LaserCalc\\exports\\',
    status: 'پیاده‌سازی نشده (فقط پوشه ساخته می‌شود)',
  },
  {
    role: 'پوشه فایل‌های موقت و کش',
    path: '%LOCALAPPDATA%\\LaserCalc\\cache\\',
    status: 'پیاده‌سازی نشده (فقط پوشه ساخته می‌شود)',
  },
  {
    role: 'گزارش‌های تشخیصی (Logs)',
    path: '%LOCALAPPDATA%\\LaserCalc\\logs\\lasercalc-desktop.log',
    status: 'پیاده‌سازی جزئی (فقط خطای بستن دیتابیس در هنگام خروج؛ بدون چرخش لاگ)',
  },
  {
    role: 'پوشه پشتیبان‌ها (Backups)',
    path: '%LOCALAPPDATA%\\LaserCalc\\backups\\',
    status: 'پیاده‌سازی نشده (فقط پوشه ساخته می‌شود؛ پشتیبان‌گیری و بازیابی وجود ندارد)',
  },
];

export function SettingsView({
  theme,
  onThemeChange,
  calendarMode,
  onCalendarChange,
  currencyMode,
  onCurrencyChange,
}: SettingsViewProps) {
  return (
    <div className="space-y-6">
      <div className="border-b border-slate-200 pb-5 dark:border-slate-800">
        <p className="text-xs text-slate-500 dark:text-slate-400">
          تنظیمات محیطی و اصول امنیتی / ذخیره‌سازی (ADR-003 و ADR-005)
        </p>
        <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
          تنظیمات پایه و مرزبندی‌های معماری
        </h1>
      </div>

      <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">پوسته ظاهری</h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">پیش‌فرض تیره · روشن اختیاری</p>
          <div className="mt-4 flex gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-950">
            <button
              type="button"
              onClick={() => onThemeChange('dark')}
              className={`flex-1 rounded-md py-2 text-xs font-medium transition-colors ${
                theme === 'dark'
                  ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                  : 'text-slate-600 dark:text-slate-400'
              }`}
            >
              تیره
            </button>
            <button
              type="button"
              onClick={() => onThemeChange('light')}
              className={`flex-1 rounded-md py-2 text-xs font-medium transition-colors ${
                theme === 'light'
                  ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                  : 'text-slate-600 dark:text-slate-400'
              }`}
            >
              روشن
            </button>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">تقویم نمایشی</h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">ذخیره‌سازی دیتابیس همیشه UTC</p>
          <div className="mt-4 flex gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-950">
            <button
              type="button"
              onClick={() => onCalendarChange('jalali')}
              className={`flex-1 rounded-md py-2 text-xs font-medium transition-colors ${
                calendarMode === 'jalali'
                  ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                  : 'text-slate-600 dark:text-slate-400'
              }`}
            >
              شمسی (جلالی)
            </button>
            <button
              type="button"
              onClick={() => onCalendarChange('gregorian')}
              className={`flex-1 rounded-md py-2 text-xs font-medium transition-colors ${
                calendarMode === 'gregorian'
                  ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                  : 'text-slate-600 dark:text-slate-400'
              }`}
            >
              میلادی
            </button>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">واحد پول نمایشی</h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">تومان پیش‌فرض · ریال اختیاری</p>
          <div className="mt-4 flex gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-950">
            <button
              type="button"
              onClick={() => onCurrencyChange('IRT')}
              className={`flex-1 rounded-md py-2 text-xs font-medium transition-colors ${
                currencyMode === 'IRT'
                  ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                  : 'text-slate-600 dark:text-slate-400'
              }`}
            >
              تومان (IRT)
            </button>
            <button
              type="button"
              onClick={() => onCurrencyChange('IRR')}
              className={`flex-1 rounded-md py-2 text-xs font-medium transition-colors ${
                currencyMode === 'IRR'
                  ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                  : 'text-slate-600 dark:text-slate-400'
              }`}
            >
              ریال (IRR)
            </button>
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="border-b border-slate-200 px-6 py-4 dark:border-slate-800">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            جداسازی کامل برنامه از داده‌های کاربر در ویندوز
          </h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            هدف معماری، جداسازی داده‌های کاربر از پوشه نصب است. حفظ داده‌ها هنگام ارتقا و حذف نصب، و
            همچنین نبود نوشتن داخل پوشه نصب، هنوز روی VM واقعی ویندوز ۱۰/۱۱ آزمایش و تأیید نشده است.
          </p>
        </div>
        <dl className="divide-y divide-slate-200 dark:divide-slate-800">
          {DATA_PATHS.map((row) => (
            <div key={row.role} className="flex flex-col gap-1 px-6 py-3.5 sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-0.5">
                <dt className="text-sm text-slate-700 dark:text-slate-300">{row.role}</dt>
                <p className="text-xs text-slate-500 dark:text-slate-400">{row.status}</p>
              </div>
              <dd className="font-eng text-xs text-slate-600 dark:text-slate-400 shrink-0">{row.path}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            مرز امنیتی واقعی پردازشگر پایتون (ADR-005)
          </h2>
          <ul className="mt-3 space-y-2 text-sm leading-6 text-slate-600 dark:text-slate-400">
            <li>اعمال‌شده در طراحی: بدون پورت شبکه TCP، فقط لوله stdin/stdout و بدون دسترسی SQLite.</li>
            <li>اعمال‌شده در ویندوز: اتصال به Windows Job Object برای بستن هم‌زمان پردازه فرزند.</li>
            <li>غیرتضمینی در سطح سیستم‌عامل: ایزوله‌سازی شبکه/فایل‌سیستم OS (مانند AppContainer) هنوز فعال نشده و ادعا نمی‌شود.</li>
          </ul>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            سیاست نگاشت لایه‌ها و چوب نامنظم
          </h2>
          <ul className="mt-3 space-y-2 text-sm leading-6 text-slate-600 dark:text-slate-400">
            <li>نگاشت رنگ و نام لایه‌ها کاملاً قابل تنظیم توسط کاربر است؛ هیچ رنگ ثابتی برای برش یا حکاکی فرض نمی‌شود.</li>
            <li>ورود ابعاد چوب طبیعی نامنظم در فاز ۲ به صورت دستی انجام می‌شود؛ استخراج از عکس به فازهای بعدی موکول شده است.</li>
            <li>دقت ±۵ تا ۱۰ درصد در تخمین زمان صرفاً یک هدف آزمایشی بلندمدت پس از کالیبراسیون دستگاه Ruida است.</li>
          </ul>
        </div>
      </section>
    </div>
  );
}
