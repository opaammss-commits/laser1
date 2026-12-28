import { useEffect, useState } from 'react';
import { Calculator, Cpu, Database, FileCode2, Gauge, LayoutDashboard, Moon, Settings2, Sun } from 'lucide-react';
import { BenchmarkCanvasView } from './components/BenchmarkCanvasView';
import { ProfilesView } from './components/ProfilesView';
import { DxfAnalysisView } from './components/DxfAnalysisView';
import { MoneyVerifierView } from './components/MoneyVerifierView';
import { OverviewView } from './components/OverviewView';
import { SettingsView } from './components/SettingsView';
import type { CalendarMode, CurrencyMode, ThemeMode } from './lib/formatters';

type TabId = 'overview' | 'dxf' | 'benchmark' | 'money' | 'profiles' | 'settings';

const NAV_ITEMS: Array<{ id: TabId; label: string; icon: typeof LayoutDashboard }> = [
  { id: 'overview', label: 'نمای کلی فاز صفر', icon: LayoutDashboard },
  { id: 'dxf', label: 'تحلیل فایل DXF', icon: FileCode2 },
  { id: 'benchmark', label: 'آزمون ۲۰٬۰۰۰ المان', icon: Gauge },
  { id: 'money', label: 'تبدیل دقیق ریال / تومان', icon: Calculator },
  { id: 'profiles', label: 'پروفایل دستگاه و مواد', icon: Database },
  { id: 'settings', label: 'تنظیمات و مرزبندی‌ها', icon: Settings2 },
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

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <div className="flex min-h-screen flex-col lg:flex-row">
        <aside className="w-full border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 lg:flex lg:w-64 lg:shrink-0 lg:flex-col lg:border-b-0 lg:border-e">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-slate-800">
            <div className="flex items-center gap-2.5">
              <Cpu className="h-5 w-5 text-orange-600 dark:text-orange-500" aria-hidden="true" />
              <span className="font-eng text-lg font-medium tracking-tight text-slate-900 dark:text-slate-100">
                LaserCalc
              </span>
            </div>
            <button
              type="button"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              aria-label={theme === 'dark' ? 'تغییر به پوسته روشن' : 'تغییر به پوسته تیره'}
              className="rounded-lg p-2 text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>

          <nav aria-label="ناوبری اصلی" className="flex gap-1 overflow-x-auto p-3 lg:flex-1 lg:flex-col">
            {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
              const active = activeTab === id;
              return (
                <button
                  key={id}
                  type="button"
                  data-testid={`nav-${id}-tab`}
                  onClick={() => setActiveTab(id)}
                  className={`flex shrink-0 items-center gap-3 whitespace-nowrap rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                    active
                      ? 'bg-orange-600/10 text-orange-700 dark:bg-orange-500/15 dark:text-orange-400'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100'
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{label}</span>
                </button>
              );
            })}
          </nav>

          <div className="hidden border-t border-slate-200 px-5 py-4 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400 lg:block">
            فاز صفر · آفلاین تک‌رایانه‌ای
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex items-center justify-between gap-4 border-b border-slate-200 bg-white px-6 py-3.5 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex min-w-0 items-center gap-2 text-sm text-slate-500 dark:text-slate-400">
              <span className="whitespace-nowrap">پایه فنی</span>
              <span aria-hidden="true">/</span>
              <span className="truncate font-medium text-slate-900 dark:text-slate-100">
                {TAB_TITLES[activeTab]}
              </span>
            </div>

            <button
              type="button"
              onClick={() => setCurrencyMode(currencyMode === 'IRT' ? 'IRR' : 'IRT')}
              className="whitespace-nowrap shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              نمایش پول: {currencyMode === 'IRT' ? 'تومان' : 'ریال'}
            </button>
          </header>

          <main className="mx-auto w-full max-w-7xl flex-1 p-6 lg:p-8">
            {activeTab === 'overview' && (
              <OverviewView
                calendarMode={calendarMode}
                currencyMode={currencyMode}
                onNavigate={setActiveTab}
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
