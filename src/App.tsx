import { useEffect, useState } from 'react';
import {
  Calculator,
  Cpu,
  Database,
  FileCode2,
  Gauge,
  LayoutDashboard,
  Menu,
  Moon,
  Settings2,
  Sun,
  X,
} from 'lucide-react';
import { BenchmarkCanvasView } from './components/BenchmarkCanvasView';
import { ProfilesView } from './components/ProfilesView';
import { DxfAnalysisView } from './components/DxfAnalysisView';
import { MoneyVerifierView } from './components/MoneyVerifierView';
import { OverviewView } from './components/OverviewView';
import { SettingsView } from './components/SettingsView';
import type { CalendarMode, CurrencyMode, ThemeMode } from './lib/formatters';

type TabId = 'overview' | 'dxf' | 'benchmark' | 'money' | 'profiles' | 'settings';

const NAV_ITEMS: Array<{ id: TabId; label: string; description: string; icon: typeof LayoutDashboard }> = [
  { id: 'overview', label: 'نمای کلی', description: 'وضعیت پایه فنی برنامه', icon: LayoutDashboard },
  { id: 'dxf', label: 'تحلیل فایل DXF', description: 'ورود و بررسی فایل‌های برش', icon: FileCode2 },
  { id: 'benchmark', label: 'آزمون کارایی', description: 'آزمون ۲۰٬۰۰۰ المان', icon: Gauge },
  { id: 'money', label: 'تبدیل واحد پول', description: 'تبدیل دقیق ریال و تومان', icon: Calculator },
  { id: 'profiles', label: 'دستگاه و مواد', description: 'پروفایل‌های ذخیره‌شده', icon: Database },
  { id: 'settings', label: 'تنظیمات', description: 'تنظیمات و مرزبندی‌ها', icon: Settings2 },
];

const TAB_TITLES: Record<TabId, string> = {
  overview: 'نمای کلی فاز صفر',
  dxf: 'تحلیل فایل DXF',
  benchmark: 'آزمون کارایی ۲۰٬۰۰۰ المان',
  money: 'آزمایشگر تبدیل تومان و ریال',
  profiles: 'پروفایل دستگاه و مواد',
  settings: 'تنظیمات و مرزبندی‌های معماری',
};

function readStored<T extends string>(key: string, allowed: readonly T[], fallback: T): T {
  try {
    const val = window.localStorage.getItem(key) as T | null;
    return val && allowed.includes(val) ? val : fallback;
  } catch {
    return fallback;
  }
}

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>('overview');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [theme, setTheme] = useState<ThemeMode>(() =>
    readStored('lasercalc.theme', ['dark', 'light'] as const, 'dark'),
  );
  const [calendarMode, setCalendarMode] = useState<CalendarMode>(() =>
    readStored('lasercalc.calendar', ['jalali', 'gregorian'] as const, 'jalali'),
  );
  const [currencyMode, setCurrencyMode] = useState<CurrencyMode>(() =>
    readStored('lasercalc.currency', ['IRT', 'IRR'] as const, 'IRT'),
  );

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle('dark', theme === 'dark');
    try {
      window.localStorage.setItem('lasercalc.theme', theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  useEffect(() => {
    try {
      window.localStorage.setItem('lasercalc.calendar', calendarMode);
    } catch {
      // ignore
    }
  }, [calendarMode]);

  useEffect(() => {
    try {
      window.localStorage.setItem('lasercalc.currency', currencyMode);
    } catch {
      // ignore
    }
  }, [currencyMode]);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileMenuOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileMenuOpen]);

  const selectTab = (tab: TabId) => {
    setActiveTab(tab);
    setMobileMenuOpen(false);
  };

  const toggleTheme = () => setTheme((current) => (current === 'dark' ? 'light' : 'dark'));

  const navigation = (
    <div className="flex h-full flex-col bg-white dark:bg-[#11151c]">
      <div className="flex h-[76px] shrink-0 items-center justify-between border-b border-slate-200 px-5 dark:border-[#252c38]">
        <button
          type="button"
          onClick={() => selectTab('overview')}
          className="flex items-center gap-3 rounded-lg text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-500"
          aria-label="رفتن به نمای کلی LaserCalc"
        >
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-500/10 text-amber-600 dark:text-amber-400">
            <Cpu className="h-5 w-5" aria-hidden="true" />
          </span>
          <span className="min-w-0">
            <span className="block font-eng text-base font-semibold tracking-tight text-slate-900 dark:text-slate-100">LaserCalc</span>
            <span className="mt-0.5 block text-[11px] text-slate-500 dark:text-slate-400">مدیریت کارگاه لیزر</span>
          </span>
        </button>
        <button
          type="button"
          onClick={() => setMobileMenuOpen(false)}
          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800 lg:hidden"
          aria-label="بستن منو"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav aria-label="ناوبری اصلی" className="flex-1 space-y-1 overflow-y-auto px-3 py-5">
        <p className="mb-3 px-3 text-[11px] font-medium text-slate-400 dark:text-slate-500">فضای کاری</p>
        {NAV_ITEMS.map(({ id, label, description, icon: Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              data-testid={`nav-${id}-tab`}
              aria-current={active ? 'page' : undefined}
              onClick={() => selectTab(id)}
              className={`group flex w-full items-center gap-3 rounded-xl px-3 py-3 text-start transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-500 ${
                active
                  ? 'bg-amber-500/10 text-amber-700 dark:bg-amber-500/10 dark:text-amber-400'
                  : 'text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-[#1b212c] dark:hover:text-slate-100'
              }`}
            >
              <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg transition-colors ${
                active
                  ? 'bg-amber-500/10 text-amber-700 dark:text-amber-400'
                  : 'bg-slate-100 text-slate-500 group-hover:text-slate-800 dark:bg-[#1b212c] dark:text-slate-400 dark:group-hover:text-slate-200'
              }`}>
                <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium">{label}</span>
                <span className={`mt-0.5 block truncate text-[11px] ${
                  active ? 'text-amber-700/70 dark:text-amber-400/70' : 'text-slate-400 dark:text-slate-500'
                }`}>{description}</span>
              </span>
              {active && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-amber-500" />}
            </button>
          );
        })}
      </nav>

      <div className="shrink-0 border-t border-slate-200 p-3 dark:border-[#252c38]">
        <button
          type="button"
          onClick={toggleTheme}
          className="flex w-full items-center justify-between rounded-xl px-3 py-3 text-sm text-slate-600 transition-colors hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-[#1b212c]"
        >
          <span className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-500 dark:bg-[#1b212c] dark:text-slate-400">
              {theme === 'dark' ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}
            </span>
            <span>{theme === 'dark' ? 'پوسته روشن' : 'پوسته تیره'}</span>
          </span>
          <span className="text-[11px] text-slate-400">{theme === 'dark' ? 'تیره' : 'روشن'}</span>
        </button>
        <p className="px-3 pb-1 pt-2 text-[10px] text-slate-400 dark:text-slate-600">نسخه دسکتاپ · محیط محلی</p>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-[#0d1014] dark:text-slate-100">
      <div className="flex min-h-screen">
        <aside className="sticky top-0 hidden h-screen w-[272px] shrink-0 border-e border-slate-200 dark:border-[#252c38] lg:block">
          {navigation}
        </aside>

        {mobileMenuOpen && (
          <div
            className="fixed inset-0 z-50 flex bg-slate-950/50 backdrop-blur-[2px] lg:hidden"
            onMouseDown={(event) => {
              if (event.target === event.currentTarget) setMobileMenuOpen(false);
            }}
          >
            <aside className="h-full w-[min(300px,86vw)] shadow-2xl" aria-label="منوی کناری">
              {navigation}
            </aside>
          </div>
        )}

        <div className="flex min-h-screen min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex h-[68px] shrink-0 items-center justify-between gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur-md dark:border-[#252c38] dark:bg-[#11151c]/90 sm:px-6 lg:px-8">
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileMenuOpen(true)}
                className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-[#1b212c] lg:hidden"
                aria-label="باز کردن منوی اصلی"
                aria-expanded={mobileMenuOpen}
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="min-w-0">
                <p className="hidden text-[11px] text-slate-400 dark:text-slate-500 sm:block">فضای کاری / پایه فنی</p>
                <h1 className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100 sm:mt-0.5 sm:text-base">
                  {TAB_TITLES[activeTab]}
                </h1>
              </div>
            </div>

            <button
              type="button"
              onClick={() => setCurrencyMode((current) => (current === 'IRT' ? 'IRR' : 'IRT'))}
              className="shrink-0 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 dark:border-[#303948] dark:bg-[#171d27] dark:text-slate-200 dark:hover:bg-[#202938]"
              aria-label="تغییر واحد نمایش پول"
            >
              {currencyMode === 'IRT' ? 'تومان' : 'ریال'}
            </button>
          </header>

          <main className="mx-auto w-full max-w-[1600px] flex-1 p-4 sm:p-6 lg:p-8">
            {activeTab === 'overview' && (
              <OverviewView
                calendarMode={calendarMode}
                currencyMode={currencyMode}
                onNavigate={selectTab}
              />
            )}
            {activeTab === 'dxf' && <DxfAnalysisView />}
            {activeTab === 'benchmark' && <BenchmarkCanvasView theme={theme} />}
            {activeTab === 'money' && <MoneyVerifierView currencyMode={currencyMode} />}
            {activeTab === 'profiles' && <ProfilesView />}
            {activeTab === 'settings' && (
              <SettingsView
                theme={theme}
                onThemeChange={setTheme}
                calendarMode={calendarMode}
                onCalendarChange={setCalendarMode}
                currencyMode={currencyMode}
                onCurrencyChange={setCurrencyMode}
              />
            )}
          </main>
        </div>
      </div>
    </div>
  );
}
