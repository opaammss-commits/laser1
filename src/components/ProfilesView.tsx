import { useCallback, useEffect, useState } from 'react';

type ProfileCategory = 'machine' | 'material';
interface PersistentProfile {
  id: string;
  category: ProfileCategory;
  name: string;
  payload: Record<string, unknown>;
  isDefault: boolean;
}
const EMPTY_PAYLOAD = '{\n  \n}';

async function invoke<T>(command: string, args?: Record<string, unknown>): Promise<T> {
  const api = window.__TAURI__?.core;
  if (!api?.invoke) throw new Error('این بخش فقط در نسخه دسکتاپ قابل استفاده است.');
  const typedInvoke = api.invoke.bind(api) as <R>(
    command: string,
    args?: Record<string, unknown>,
  ) => Promise<R>;
  return typedInvoke<T>(command, args);
}

export function ProfilesView() {
  const [category, setCategory] = useState<ProfileCategory>('machine');
  const [profiles, setProfiles] = useState<PersistentProfile[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [payloadText, setPayloadText] = useState(EMPTY_PAYLOAD);
  const [isDefault, setIsDefault] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const rows = await invoke<PersistentProfile[]>('list_profiles', { category });
    setProfiles(rows);
    if (selectedId && !rows.some((row) => row.id === selectedId)) {
      setSelectedId(null);
      setName('');
      setPayloadText(EMPTY_PAYLOAD);
      setIsDefault(false);
    }
  }, [category, selectedId]);

  useEffect(() => {
    setError(null);
    void refresh().catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
  }, [refresh]);

  function startNew() {
    setSelectedId(null);
    setName('');
    setPayloadText(EMPTY_PAYLOAD);
    setIsDefault(profiles.length === 0);
    setError(null);
    setNotice(null);
  }

  function selectProfile(profile: PersistentProfile) {
    setSelectedId(profile.id);
    setName(profile.name);
    setPayloadText(JSON.stringify(profile.payload, null, 2));
    setIsDefault(profile.isDefault);
    setError(null);
    setNotice(null);
  }

  async function save() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const parsed: unknown = JSON.parse(payloadText);
      if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') {
        throw new Error('محتوای تنظیمات باید یک شیء JSON باشد.');
      }
      const profile: PersistentProfile = {
        id: selectedId ?? crypto.randomUUID(),
        category,
        name: name.trim(),
        payload: parsed as Record<string, unknown>,
        isDefault,
      };
      await invoke('save_profile', { profile });
      setSelectedId(profile.id);
      await refresh();
      setNotice('پروفایل ذخیره شد.');
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(profile: PersistentProfile) {
    if (!window.confirm(`پروفایل «${profile.name}» حذف شود؟`)) return;
    setBusy(true);
    setError(null);
    try {
      await invoke('delete_profile', { category, id: profile.id });
      if (selectedId === profile.id) startNew();
      await refresh();
      setNotice('پروفایل حذف شد.');
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <p className="text-xs text-slate-500 dark:text-slate-400">ذخیره‌سازی محلی · SQLite · نسخه طرح‌واره ۲</p>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">پروفایل دستگاه و مواد</h1>
        <p className="text-sm leading-7 text-slate-600 dark:text-slate-400">
          تنظیمات هر دستگاه و هر ضخامت ماده جداگانه ذخیره می‌شود. داده‌ها در پوشه اطلاعات کاربر قرار می‌گیرند، نه پوشه نصب برنامه.
        </p>
      </header>

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" data-testid="profile-category-machine" onClick={() => { setCategory('machine'); startNew(); }}
          className={`rounded-lg px-4 py-2 text-sm ${category === 'machine' ? 'bg-orange-600 text-white' : 'border border-slate-300 dark:border-slate-700'}`}>
          دستگاه‌ها
        </button>
        <button type="button" data-testid="profile-category-material" onClick={() => { setCategory('material'); startNew(); }}
          className={`rounded-lg px-4 py-2 text-sm ${category === 'material' ? 'bg-orange-600 text-white' : 'border border-slate-300 dark:border-slate-700'}`}>
          مواد و ضخامت‌ها
        </button>
        <button type="button" onClick={startNew} className="ms-auto rounded-lg border border-slate-300 px-4 py-2 text-sm dark:border-slate-700">
          پروفایل جدید
        </button>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 font-semibold">پروفایل‌های ذخیره‌شده</h2>
          {profiles.length === 0 ? <p className="py-8 text-center text-sm text-slate-500">هنوز پروفایلی ثبت نشده است.</p> : (
            <ul className="space-y-2">
              {profiles.map((profile) => (
                <li key={profile.id} className="flex items-center gap-2">
                  <button type="button" onClick={() => selectProfile(profile)}
                    className={`min-w-0 flex-1 rounded-lg border p-3 text-start ${selectedId === profile.id ? 'border-orange-500 bg-orange-50 dark:bg-orange-950/20' : 'border-slate-200 dark:border-slate-800'}`}>
                    <span className="block truncate text-sm font-medium">{profile.name}</span>
                    <span className="mt-1 block text-xs text-slate-500">{profile.isDefault ? 'پروفایل پیش‌فرض' : 'پروفایل ذخیره‌شده'}</span>
                  </button>
                  <button type="button" disabled={busy} onClick={() => void remove(profile)}
                    className="rounded-lg px-3 py-2 text-xs text-red-600 hover:bg-red-50 disabled:opacity-50 dark:hover:bg-red-950/30">حذف</button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="font-semibold">{selectedId ? 'ویرایش پروفایل' : 'پروفایل جدید'}</h2>
          <label className="block space-y-1 text-sm">
            <span>نام پروفایل</span>
            <input data-testid="profile-name" value={name} onChange={(event) => setName(event.target.value)} maxLength={120}
              className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 outline-none focus:border-orange-500 dark:border-slate-700" placeholder={category === 'machine' ? 'مثلاً دستگاه CO2 کارگاه' : 'مثلاً MDF سه میلی‌متر'} />
          </label>
          <label className="block space-y-1 text-sm">
            <span>پارامترهای فنی (JSON)</span>
            <textarea data-testid="profile-payload" value={payloadText} onChange={(event) => setPayloadText(event.target.value)} rows={12} spellCheck={false}
              className="w-full rounded-lg border border-slate-300 bg-slate-950 p-3 font-mono text-xs leading-6 text-slate-100 outline-none focus:border-orange-500 dark:border-slate-700" />
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={isDefault} onChange={(event) => setIsDefault(event.target.checked)} />
            پروفایل پیش‌فرض این دسته باشد
          </label>
          <div className="rounded-lg bg-slate-50 p-3 text-xs leading-6 text-slate-600 dark:bg-slate-950 dark:text-slate-400">
            {category === 'machine' ? (
              <>
                کلیدهای قابل اعمال در تخمین برداری:
                <code className="mx-1">acceleration_mm_per_s2</code>،
                <code className="mx-1">path_start_overhead_seconds</code>،
                <code className="mx-1">calibration_factor</code> و
                <code className="mx-1">operation_calibration_factors</code>.
                کلید عملیات: cut، vector_engrave و score.
              </>
            ) : (
              <>
                کلیدهای قابل اعمال در تخمین برداری:
                <code className="mx-1">operation_speeds_mm_s</code>،
                <code className="mx-1">pass_counts</code> و
                <code className="mx-1">pierce_delay_seconds</code>.
                سرعت‌ها بر حسب mm/s و با کلیدهای cut، vector_engrave و score ذخیره می‌شوند.
                ضخامت و توان ذخیره می‌شوند اما در مدل زمان فعلی دخالت ندارند.
              </>
            )}
          </div>
          <button type="button" data-testid="profile-save" disabled={busy || !name.trim()} onClick={() => void save()}
            className="rounded-lg bg-orange-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-50">
            {busy ? 'در حال ذخیره…' : 'ذخیره پروفایل'}
          </button>
          {notice && <p role="status" className="text-sm text-emerald-600">{notice}</p>}
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        </section>
      </div>
    </div>
  );
}
