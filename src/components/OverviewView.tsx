import { formatDisplayDate, formatUiNumber, type CalendarMode, type CurrencyMode } from '../lib/formatters';

interface OverviewViewProps {
  calendarMode: CalendarMode;
  currencyMode: CurrencyMode;
  onNavigate: (tab: 'overview' | 'dxf' | 'benchmark' | 'money' | 'settings') => void;
}

interface GateRow {
  id: string;
  criterion: string;
  scope: string;
  status: 'passed' | 'pending_windows' | 'open_decision';
  statusLabel: string;
}

const PHASE_0_GATES: GateRow[] = [
  {
    id: 'G0-1',
    criterion: 'قراردادهای مشترک JSON Schema و تولید خودکار TS / Python / Rust',
    scope: 'packages/contracts',
    status: 'passed',
    statusLabel: 'تأییدشده (Linux)',
  },
  {
    id: 'G0-2',
    criterion: 'ارتباط pipe دودویی JSON-RPC 2.0 پایتون با لغو همکاری‌پذیر و تفکیک stderr',
    scope: 'engine/lasercalc_engine',
    status: 'passed',
    statusLabel: 'تأییدشده (Linux)',
  },
  {
    id: 'G0-3',
    criterion: 'ذخیره‌سازی صحیح ریال (i64) و تبدیل دقیق تومان با گردسازی متقارن',
    scope: 'src/lib/money.ts + Rust',
    status: 'passed',
    statusLabel: 'تأییدشده (TS) · معلق (Cargo)',
  },
  {
    id: 'G0-4',
    criterion: 'بیلد PyInstaller (--onedir) و Windows Job Object بدون پردازه یتیم',
    scope: 'windows-latest CI',
    status: 'pending_windows',
    statusLabel: 'نیازمند محیط Windows',
  },
  {
    id: 'G0-5',
    criterion: 'نصب آفلاین WebView2 بدون اینترنت و بدون دسترسی مدیر روی Windows 10',
    scope: 'VM تمیز Windows 10/11',
    status: 'pending_windows',
    statusLabel: 'نیازمند VM آفلاین Windows',
  },
  {
    id: 'G0-6',
    criterion: 'ارزیابی عملی خروجی PDF فارسی (Typst در برابر WebView2) با متن ترکیبی',
    scope: 'tests/pdf_benchmark',
    status: 'open_decision',
    statusLabel: 'در انتظار آزمون Windows',
  },
  {
    id: 'G0-7',
    criterion: 'آزمون رندر ۲۰٬۰۰۰ المان روی بوم HTML5 Canvas در WebView2',
    scope: 'ADR-004',
    status: 'open_decision',
    statusLabel: 'آماده آزمون در تب کارایی',
  },
];

const INITIAL_MACHINE_SPECS = [
  { label: 'فناوری لیزر', value: 'CO2', isEng: true },
  { label: 'کنترلر', value: 'Ruida RD6332', isEng: true },
  { label: 'توان اسمی / واقعی تیوب', value: '120W / ~100W', isEng: true },
  { label: 'محدوده کاری میز', value: '900 × 600 mm', isEng: true },
  { label: 'نرم‌افزار کنترل', value: 'RDWorks V8', isEng: true },
  { label: 'سرعت معمول حکاکی', value: '300 mm/s', isEng: true },
  { label: 'برش MDF 3mm (سرعت)', value: '20–25 mm/s', isEng: true },
  { label: 'برش MDF 3mm (توان)', value: '50–55%', isEng: true },
];

export function OverviewView({ calendarMode, currencyMode, onNavigate }: OverviewViewProps) {
  const passedCount = PHASE_0_GATES.filter((g) => g.status === 'passed').length;
  const todayLabel = formatDisplayDate(new Date(), calendarMode);

  return (
    <div className="space-y-8">
      <section className="flex flex-col gap-4 border-b border-slate-200 pb-6 dark:border-slate-800 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-2xl space-y-2">
          <p className="text-xs text-slate-500 dark:text-slate-400">
            فاز صفر · پایه معماری و قراردادها · {todayLabel} · واحد پیش‌فرض نمایش:{' '}
            {currencyMode === 'IRT' ? 'تومان' : 'ریال'}
          </p>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100 sm:text-3xl text-balance">
            زیرساخت مهندسی LaserCalc آماده بررسی و تکمیل آزمون‌های ویندوز است
          </h1>
          <p className="text-sm leading-7 text-slate-600 dark:text-slate-400">
            هیچ محاسبه مالی در پایتون یا رابط کاربری انجام نمی‌شود و هیچ قیمت بازار فرضی در سیستم
            ثبت نشده است. فاز یک پیش از تأیید همه معیارهای پذیرش فاز صفر آغاز نخواهد شد.
          </p>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={() => onNavigate('benchmark')}
            className="whitespace-nowrap rounded-lg bg-orange-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-orange-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-500"
          >
            اجرای آزمون ۲۰٬۰۰۰ المان
          </button>
          <button
            type="button"
            onClick={() => onNavigate('dxf')}
            className="whitespace-nowrap rounded-lg border border-orange-300 bg-orange-50 px-4 py-2 text-sm font-medium text-orange-800 transition-colors hover:bg-orange-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-500 dark:border-orange-900 dark:bg-orange-950/30 dark:text-orange-300 dark:hover:bg-orange-950/50"
          >
            تحلیل فایل DXF
          </button>
          <button
            type="button"
            onClick={() => onNavigate('money')}
            className="whitespace-nowrap rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 transition-colors hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            بررسی تبدیل تومان و ریال
          </button>
        </div>
      </section>

      <section className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">معیارهای تأییدشده در محیط فعلی</p>
          <p className="num-fa mt-2 text-2xl font-semibold text-slate-900 dark:text-slate-100">
            {formatUiNumber(passedCount)} از {formatUiNumber(PHASE_0_GATES.length)}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            باقی موارد نیازمند اجرا روی Windows یا Rust toolchain هستند
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">مرجع واحد محاسبات مالی</p>
          <p className="mt-2 text-2xl font-semibold text-slate-900 dark:text-slate-100">
            Rust · ریال صحیح
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            نوع <span className="font-eng">i64</span> بدون عدد اعشاری شناور
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">وضعیت قیمت‌های پایه کارگاه</p>
          <p className="mt-2 text-2xl font-semibold text-slate-900 dark:text-slate-100">
            تنظیم‌نشده
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            تمام تعرفه‌ها توسط کاربر در فازهای بعدی وارد می‌شوند
          </p>
        </div>
      </section>

      <section className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2 rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-slate-800">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              وضعیت معیارهای پذیرش فاز صفر
            </h2>
            <span className="text-xs text-slate-500 dark:text-slate-400">
              بدون علامت‌گذاری زودهنگام
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-start text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3 text-start font-medium">شناسه</th>
                  <th className="px-4 py-3 text-start font-medium">معیار پذیرش</th>
                  <th className="px-4 py-3 text-start font-medium">دامنه</th>
                  <th className="px-4 py-3 text-start font-medium">وضعیت واقعی</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {PHASE_0_GATES.map((row) => (
                  <tr
                    key={row.id}
                    className="transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/40"
                  >
                    <td className="font-eng whitespace-nowrap px-4 py-3 text-xs text-slate-500 dark:text-slate-400">
                      {row.id}
                    </td>
                    <td className="px-4 py-3 text-slate-800 dark:text-slate-200">{row.criterion}</td>
                    <td className="font-eng whitespace-nowrap px-4 py-3 text-xs text-slate-500 dark:text-slate-400">
                      {row.scope}
                    </td>
                    <td
                      className={`whitespace-nowrap px-4 py-3 text-xs font-medium ${
                        row.status === 'passed'
                          ? 'text-emerald-700 dark:text-emerald-400'
                          : row.status === 'pending_windows'
                            ? 'text-amber-700 dark:text-amber-400'
                            : 'text-slate-600 dark:text-slate-300'
                      }`}
                    >
                      {row.statusLabel}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="border-b border-slate-200 px-5 py-4 dark:border-slate-800">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              پروفایل اولیه دستگاه هدف
            </h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              مقادیر اولیه کاربر · تمام پارامترها در فاز ۲ قابل ویرایش خواهند بود
            </p>
          </div>
          <dl className="divide-y divide-slate-200 dark:divide-slate-800">
            {INITIAL_MACHINE_SPECS.map((spec) => (
              <div key={spec.label} className="flex items-center justify-between gap-4 px-5 py-3 text-sm">
                <dt className="text-slate-600 dark:text-slate-400">{spec.label}</dt>
                <dd className="font-eng text-xs font-medium text-slate-900 dark:text-slate-100">
                  {spec.value}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </section>
    </div>
  );
}
