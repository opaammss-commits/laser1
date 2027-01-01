import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowDownToLine,
  CheckCircle2,
  FileUp,
  FolderOpen,
  Layers3,
  Loader2,
  Plus,
  RotateCw,
  Settings2,
  Trash2,
  XCircle,
} from 'lucide-react';
import {
  acceptNestingLayout,
  cancelNestingJob,
  getNestingEvents,
  inspectNestingFileLayers,
  pickNestingDxfFiles,
  pickNestingOutputDirectory,
  runNestingJob,
  type NestingPlacedPart,
  type NestingProgressEvent,
  type NestingRunResult,
  type NestingSelectedDirectory,
  type NestingSelectedFile,
  type NestingLayerInfo,
  type NestingSettings,
} from '../../services/desktopApi';

const panelClass =
  'rounded-2xl border border-slate-200 bg-white p-5 dark:border-[#222834] dark:bg-[#11151c]';
const fieldClass =
  'mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none transition focus:border-amber-500 focus:ring-2 focus:ring-amber-500/15 dark:border-[#2b3442] dark:bg-[#171d27] dark:text-[#edf0f5]';
const primaryButton =
  'inline-flex items-center justify-center gap-2 rounded-lg bg-amber-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-amber-500 disabled:cursor-not-allowed disabled:opacity-45';
const secondaryButton =
  'inline-flex items-center justify-center gap-2 rounded-lg border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-45 dark:border-[#343d4b] dark:text-[#c5ccda] dark:hover:bg-[#171d27]';

type NestingFileRow = NestingSelectedFile & {
  quantity: number;
  unitOverrideCode?: number;
};

const defaultSettings: NestingSettings = {
  sheet_width_mm: 600,
  sheet_height_mm: 900,
  edge_margin_mm: 1,
  spacing_mm: 0.1,
  rotation_step_degrees: 90,
  tolerance_mm: 0.05,
  max_optimization_strategies: 5,
};

function formatArea(value: number): string {
  return new Intl.NumberFormat('fa-IR', { maximumFractionDigits: 0 }).format(value);
}

function formatPercent(value: number): string {
  return `${new Intl.NumberFormat('fa-IR', { maximumFractionDigits: 2 }).format(value)}٪`;
}

function SheetPreview({
  parts,
  sheetBounds,
}: {
  parts: NestingPlacedPart[];
  sheetBounds: { min_x_mm: number; min_y_mm: number; max_x_mm: number; max_y_mm: number };
}) {
  const bounds = {
    minX: sheetBounds.min_x_mm,
    minY: sheetBounds.min_y_mm,
    maxX: sheetBounds.max_x_mm,
    maxY: sheetBounds.max_y_mm,
  };
  const width = Math.max(bounds.maxX - bounds.minX, 1);
  const height = Math.max(bounds.maxY - bounds.minY, 1);
  const colors = ['#d97706', '#0d9488', '#6366f1', '#db2777', '#0891b2', '#65a30d'];

  return (
    <svg
      viewBox={`${bounds.minX - 4} ${-bounds.maxY - 4} ${width + 8} ${height + 8}`}
      className="h-full max-h-72 w-full rounded-lg border border-slate-200 bg-slate-50 dark:border-[#343d4b] dark:bg-[#171d27]"
      role="img"
      aria-label="پیش‌نمایش واقعی قطعات چیده‌شده"
    >
      <rect
        x={bounds.minX}
        y={-bounds.maxY}
        width={width}
        height={height}
        fill="none"
        stroke="#94a3b8"
        strokeDasharray={`${Math.max(width, height) / 80} ${Math.max(width, height) / 120}`}
        strokeWidth={Math.max(width, height) / 500}
      />
      {parts.map((part, index) => {
        const color = colors[index % colors.length];
        const points = part.outer_points.map((point) => `${point.x_mm},${-point.y_mm}`).join(' ');
        return (
          <g key={`${part.source_file_name ?? 'file'}-${part.source_entity_handle ?? index}-${index}`}>
            <polygon points={points} fill={color} fillOpacity="0.13" stroke={color} strokeWidth={Math.max(width, height) / 450} />
            {part.operation_paths?.map((operation, operationIndex) => (
              <polyline
                key={operationIndex}
                points={operation.points.map((point) => `${point.x_mm},${-point.y_mm}`).join(' ')}
                fill="none"
                stroke={operation.operation === 'SCORE' ? '#dc2626' : '#2563eb'}
                strokeWidth={Math.max(width, height) / 350}
                strokeDasharray={operation.operation === 'SCORE' ? '5 3' : undefined}
              />
            ))}
            {part.internal_voids.map((voidPoints, voidIndex) => (
              <polygon
                key={voidIndex}
                points={voidPoints.map((point) => `${point.x_mm},${-point.y_mm}`).join(' ')}
                fill="#f8fafc"
                fillOpacity="0.8"
                stroke={color}
                strokeDasharray={`${Math.max(width, height) / 120} ${Math.max(width, height) / 180}`}
                strokeWidth={Math.max(width, height) / 600}
              />
            ))}
          </g>
        );
      })}
    </svg>
  );
}

export function NestingView() {
  const [files, setFiles] = useState<NestingFileRow[]>([]);
  const [settings, setSettings] = useState<NestingSettings>(defaultSettings);
  const [outputDirectory, setOutputDirectory] = useState<NestingSelectedDirectory | null>(null);
  const [exportEnabled, setExportEnabled] = useState(true);
  const [layerMappings, setLayerMappings] = useState<Record<string, 'CUT' | 'VECTOR_ENGRAVE' | 'SCORE' | 'IGNORE' | ''>>({});
  const [layerInfo, setLayerInfo] = useState<NestingLayerInfo[]>([]);
  const [inspectingLayers, setInspectingLayers] = useState(false);
  const [jobName, setJobName] = useState('nesting_job');
  const [exportMode, setExportMode] = useState<'preserve_source_layers_colors' | 'standardized_layers'>('preserve_source_layers_colors');
  const [standardCutLayer, setStandardCutLayer] = useState('LASER_CUT');
  const [standardCutColorIndex, setStandardCutColorIndex] = useState(1);
  const [standardEngraveLayer, setStandardEngraveLayer] = useState('LASER_ENGRAVE');
  const [standardScoreLayer, setStandardScoreLayer] = useState('LASER_SCORE');
  const [jobId, setJobId] = useState<string | null>(null);
  const [progress, setProgress] = useState<NestingProgressEvent | null>(null);
  const [liveSnapshot, setLiveSnapshot] = useState<NestingProgressEvent['snapshot']>(undefined);
  const [result, setResult] = useState<NestingRunResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [acceptingLayout, setAcceptingLayout] = useState(false);
  const [acceptRequested, setAcceptRequested] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const activeJobIdRef = useRef<string | null>(null);
  const eventPollInFlightRef = useRef(false);
  const livePreviewScrollRef = useRef({ x: 0, y: 0 });

  useEffect(() => {
    activeJobIdRef.current = jobId;
  }, [jobId]);

  // Live snapshots can resize content above the viewport's current anchor.
  // Disable document-level scroll anchoring for the duration of a nesting job
  // so WebView2 keeps the operator's viewport stable while sheets are added.
  useEffect(() => {
    if (!jobId) return undefined;
    const root = document.documentElement;
    const body = document.body;
    const previousRootValue = root.style.overflowAnchor;
    const previousBodyValue = body.style.overflowAnchor;
    root.style.overflowAnchor = 'none';
    body.style.overflowAnchor = 'none';
    return () => {
      root.style.overflowAnchor = previousRootValue;
      body.style.overflowAnchor = previousBodyValue;
    };
  }, [jobId]);

  // Restore the operator's last viewport immediately after each live-preview
  // DOM commit. This also covers WebView2 implementations where CSS scroll
  // anchoring suppression alone does not prevent native viewport adjustments.
  useLayoutEffect(() => {
    if (!jobId || liveSnapshot === undefined) return;
    const { x, y } = livePreviewScrollRef.current;
    if (Math.abs(window.scrollY - y) > 1 || Math.abs(window.scrollX - x) > 1) {
      // The app globally enables smooth scrolling. A normal scrollTo here would
      // animate the correction and expose an intermediate 49px viewport shift.
      // Use an instant scroll so live snapshot commits never animate the page.
      window.scrollTo({ left: x, top: y, behavior: 'instant' });
    }
  }, [jobId, liveSnapshot]);

  useEffect(() => () => {
    const activeJobId = activeJobIdRef.current;
    if (activeJobId) {
      void cancelNestingJob(activeJobId).catch(() => undefined);
    }
  }, []);

  const isRunning = Boolean(jobId);
  const requestedPartCount = useMemo(
    () => files.reduce((sum, file) => sum + file.quantity, 0),
    [files],
  );
  const aggregateWaste = useMemo(() => {
    if (!result?.sheets.length) return 0;
    const usable = result.sheets.reduce((sum, sheet) => sum + sheet.usable_area_mm2, 0);
    const waste = result.sheets.reduce((sum, sheet) => sum + sheet.waste_area_mm2, 0);
    return usable > 0 ? waste / usable * 100 : 0;
  }, [result]);

  useEffect(() => {
    if (!jobId) return undefined;
    const timer = window.setInterval(() => {
      if (eventPollInFlightRef.current) return;
      eventPollInFlightRef.current = true;
      void getNestingEvents().then((events) => {
        for (const event of events) {
          if (event.params.job_id !== jobId) continue;
          if (event.method === 'job.progress') {
            const progressEvent = event.params as NestingProgressEvent;
            setProgress((current) => {
              if (!current || current.job_id !== jobId) return progressEvent;
              const currentSequence = current.snapshot?.sequence ?? -1;
              const nextSequence = progressEvent.snapshot?.sequence ?? currentSequence;
              if (progressEvent.percent < current.percent) return current;
              if (
                progressEvent.percent === current.percent
                && progressEvent.stage === current.stage
                && nextSequence <= currentSequence
              ) return current;
              return progressEvent;
            });
            if (progressEvent.snapshot) {
              livePreviewScrollRef.current = { x: window.scrollX, y: window.scrollY };
              setLiveSnapshot((current) => {
                const next = progressEvent.snapshot!;
                if (!current) return next;
                const currentIsComplete = current.placed_part_count === current.total_part_count;
                const nextIsComplete = next.placed_part_count === next.total_part_count;
                // Keep the last fully placed preview actionable while later
                // strategies are still producing partial snapshots.
                if (currentIsComplete && !nextIsComplete) return current;
                // The event endpoint can replay the latest snapshot on every
                // poll. Ignore duplicate sequence numbers to avoid redundant
                // React updates and WebView layout/scroll churn.
                return next.sequence > current.sequence ? next : current;
              });
            }
          } else if (event.method === 'job.result') {
            const payload = event.params as {
              job_id: string;
              result?: NestingRunResult;
              error?: string;
              status?: string;
            };
            if (payload.result) {
              setResult(payload.result);
              setNotice(payload.result.accepted_snapshot
                ? 'چیدمان زنده‌ای که تأیید کردی، دقیقاً همان نسخه منجمد و دوباره اعتبارسنجی شد.'
                : payload.result.complete
                  ? 'چیدمان کامل شد و تمام کنترل‌های اعتبارسنجی موفق بودند.'
                  : 'چیدمان انجام شد، اما بعضی قطعات در ورق‌ها جا نشدند.');
            } else if (payload.status === 'cancelled') {
              setNotice('عملیات چیدمان لغو شد.');
            } else {
              setError(payload.error ?? 'اجرای چیدمان ناموفق بود.');
            }
            setJobId(null);
            setBusy(false);
          }
        }
      }).catch((eventError) => {
        setError(eventError instanceof Error ? eventError.message : 'دریافت وضعیت چیدمان ناموفق بود.');
      }).finally(() => {
        eventPollInFlightRef.current = false;
      });
    }, 100);
    return () => window.clearInterval(timer);
  }, [jobId]);

  async function addFiles() {
    setError(null);
    setNotice(null);
    try {
      const selected = await pickNestingDxfFiles();
      if (!selected.length) return;
      setInspectingLayers(true);
      const existing = new Set(files.map((file) => file.fileName.toLocaleLowerCase()));
      const fresh = selected.filter((file) => !existing.has(file.fileName.toLocaleLowerCase()));
      const inspected = await Promise.all(fresh.map(async (file) => ({
        file,
        layers: await inspectNestingFileLayers(file.fileToken),
      })));
      setFiles((current) => [...current, ...inspected.map(({ file }) => ({ ...file, quantity: 1 }))]);
      setLayerInfo((current) => {
        const counts = new Map(current.map((item) => [item.layerName, item.entityCount]));
        for (const { layers } of inspected) for (const item of layers) counts.set(item.layerName, (counts.get(item.layerName) ?? 0) + item.entityCount);
        return [...counts].map(([layerName, entityCount]) => ({ layerName, entityCount })).sort((x, y) => x.layerName.localeCompare(y.layerName));
      });
      setLayerMappings((current) => {
        const next = { ...current };
        for (const { layers } of inspected) for (const item of layers) if (!(item.layerName in next)) next[item.layerName] = '';
        return next;
      });
    } catch (eventError) {
      setError(eventError instanceof Error ? eventError.message : 'انتخاب فایل‌ها ناموفق بود.');
    } finally {
      setInspectingLayers(false);
    }
  }

  async function chooseOutputDirectory() {
    setError(null);
    try {
      const selected = await pickNestingOutputDirectory();
      if (selected) setOutputDirectory(selected);
    } catch (eventError) {
      setError(eventError instanceof Error ? eventError.message : 'انتخاب پوشه خروجی ناموفق بود.');
    }
  }

  function updateSetting<K extends keyof NestingSettings>(key: K, value: NestingSettings[K]) {
    setSettings((current) => ({ ...current, [key]: value }));
  }

  async function startNesting() {
    setError(null);
    setNotice(null);
    setResult(null);
    setLiveSnapshot(undefined);
    setAcceptRequested(false);
    if (!files.length) {
      setError('ابتدا حداقل یک فایل DXF انتخاب کنید.');
      return;
    }
    const operationMapping = Object.fromEntries(
      Object.entries(layerMappings).filter(([, operation]) => operation !== ''),
    ) as Record<string, 'CUT' | 'VECTOR_ENGRAVE' | 'SCORE' | 'IGNORE'>;
    const unmappedLayers = layerInfo.filter((layer) => !operationMapping[layer.layerName]);
    if (unmappedLayers.length) {
      setError(`برای همه لایه‌ها عملیات تعیین کنید: ${unmappedLayers.map((layer) => layer.layerName).join('، ')}`);
      return;
    }
    if (!Object.keys(operationMapping).length) {
      setError('هیچ لایه‌ای برای چیدمان شناسایی نشده است.');
      return;
    }
    if (exportEnabled && !outputDirectory) {
      setError('برای ذخیره خروجی DXF، پوشه مقصد را انتخاب کنید.');
      return;
    }
    setBusy(true);
    try {
      const accepted = await runNestingJob({
        files: files.map((file) => ({
          fileToken: file.fileToken,
          quantity: file.quantity,
          ...(file.unitOverrideCode === undefined ? {} : { unitOverrideCode: file.unitOverrideCode }),
        })),
        settings,
        operationMapping,
        exportEnabled,
        outputDirectoryToken: outputDirectory?.directoryToken,
        jobName,
        exportMode,
        standardCutLayer,
        standardCutColorIndex,
        standardEngraveLayer,
        standardScoreLayer,
      });
      setJobId(accepted.job_id);
      setProgress({
        job_id: accepted.job_id,
        stage: 'accepted',
        percent: 0,
        status: 'running',
        message: 'درخواست به موتور ارسال شد.',
      });
    } catch (eventError) {
      setBusy(false);
      setError(eventError instanceof Error ? eventError.message : 'شروع چیدمان ناموفق بود.');
    }
  }

  async function cancelNesting() {
    if (!jobId) return;
    try {
      await cancelNestingJob(jobId);
      setNotice('درخواست لغو ارسال شد؛ موتور در اولین نقطه امن عملیات را متوقف می‌کند.');
    } catch (eventError) {
      setError(eventError instanceof Error ? eventError.message : 'لغو عملیات ناموفق بود.');
    }
  }

  async function acceptCurrentLayout() {
    if (!jobId || !liveSnapshot || liveSnapshot.placed_part_count !== liveSnapshot.total_part_count) return;
    setAcceptingLayout(true);
    setError(null);
    try {
      setNotice('درخواست تأیید چیدمان در حال ارسال است…');
      const response = await acceptNestingLayout(jobId, liveSnapshot.sequence);
      if (!response.accepted) {
        setNotice(null);
        setError('موتور دیگر در حال بهینه‌سازی نیست؛ نتیجه نهایی را بررسی کن.');
      } else {
        setAcceptRequested(true);
        setNotice('درخواست تأیید ارسال شد؛ موتور همین چیدمان قابل‌مشاهده را منجمد و اعتبارسنجی می‌کند.');
      }
    } catch (eventError) {
      setError(eventError instanceof Error ? eventError.message : 'تأیید چیدمان ناموفق بود.');
    } finally {
      setAcceptingLayout(false);
    }
  }

  const progressPercent = Math.max(0, Math.min(100, progress?.percent ?? 0));

  return (
    <section className="space-y-6" dir="rtl">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-amber-600 dark:text-amber-400">ابزارهای تولید</p>
          <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-[#edf0f5]">
            چیدمان قطعات (Nesting)
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500 dark:text-[#8b96aa]">
            چیدمان چندورقی فایل‌های DXF با تنظیم فاصله، حاشیه، چرخش و تعداد هر قطعه؛ بدون قراردادن قطعه داخل حفره قطعه دیگر.
          </p>
        </div>
        <span className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium ${isRunning ? 'border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300' : result?.complete ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300' : 'border-slate-300 text-slate-600 dark:border-[#343d4b] dark:text-[#a5b0c2]'}`}>
          {isRunning ? <Loader2 className="h-4 w-4 animate-spin" /> : result?.complete ? <CheckCircle2 className="h-4 w-4" /> : <Layers3 className="h-4 w-4" />}
          {isRunning ? 'در حال چیدمان' : result?.complete ? 'چیدمان معتبر' : 'موتور آماده'}
        </span>
      </header>

      {error && <div className="flex items-start gap-2 rounded-xl border border-rose-500/25 bg-rose-500/5 p-3 text-sm text-rose-700 dark:text-rose-300" role="alert"><XCircle className="mt-0.5 h-4 w-4 shrink-0" />{error}</div>}
      {notice && <div data-testid="nesting-notice" className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3 text-sm text-emerald-700 dark:text-emerald-300" role="status">{notice}</div>}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.15fr)_minmax(340px,0.85fr)]">
        <div className="space-y-5">
          <section className={panelClass} aria-labelledby="nesting-import-title">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 id="nesting-import-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">فایل‌های ورودی</h2>
                <p className="mt-1 text-xs text-slate-500 dark:text-[#8b96aa]">انتخاب هم‌زمان چند فایل DXF و تعیین تعداد مستقل هر فایل</p>
              </div>
              <button type="button" data-testid="nesting-add-files" className={secondaryButton} onClick={() => void addFiles()} disabled={isRunning}>
                <FileUp className="h-4 w-4" /> افزودن فایل DXF
              </button>
            </div>

            {files.length === 0 ? (
              <div className="mt-4 flex min-h-36 flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50/70 px-4 py-6 text-center dark:border-[#343d4b] dark:bg-[#171d27]">
                <FileUp className="h-7 w-7 text-slate-400" />
                <p className="mt-3 text-sm font-medium text-slate-700 dark:text-[#c5ccda]">هنوز فایلی انتخاب نشده است</p>
                <p className="mt-1 text-xs text-slate-500 dark:text-[#7f8b9e]">فایل‌های دارای واحد نامشخص به انتخاب واحد نیاز دارند.</p>
                <button type="button" data-testid="nesting-add-files-empty" className={`${primaryButton} mt-4`} onClick={() => void addFiles()} disabled={isRunning}>
                  <Plus className="h-4 w-4" /> انتخاب فایل‌ها
                </button>
              </div>
            ) : (
              <div className="mt-4 space-y-2">
                {files.map((file, index) => (
                  <div key={file.fileToken} className="grid gap-3 rounded-xl border border-slate-200 p-3 dark:border-[#2b3442] sm:grid-cols-[minmax(0,1fr)_100px_150px_36px] sm:items-center">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-800 dark:text-[#edf0f5]">{file.fileName}</p>
                      <p className="mt-1 text-[11px] text-slate-500 dark:text-[#7f8b9e]">فایل {index + 1}</p>
                    </div>
                    <label className="text-xs text-slate-600 dark:text-[#a5b0c2]">
                      تعداد
                      <input data-testid={`nesting-file-quantity-${index}`} className={fieldClass} type="number" min={1} max={10000} step={1} value={file.quantity}
                        disabled={isRunning}
                        onChange={(event) => setFiles((current) => current.map((item) => item.fileToken === file.fileToken ? { ...item, quantity: Math.max(1, Math.min(10000, Number(event.target.value) || 1)) } : item))} />
                    </label>
                    <label className="text-xs text-slate-600 dark:text-[#a5b0c2]">
                      واحد فایل
                      <select data-testid={`nesting-file-unit-${index}`} className={fieldClass} value={file.unitOverrideCode ?? ''} disabled={isRunning}
                        onChange={(event) => setFiles((current) => current.map((item) => item.fileToken === file.fileToken ? { ...item, unitOverrideCode: event.target.value === '' ? undefined : Number(event.target.value) } : item))}>
                        <option value="">واحد درج‌شده در DXF</option>
                        <option value="4">میلی‌متر</option>
                        <option value="1">اینچ</option>
                        <option value="5">سانتی‌متر</option>
                        <option value="6">متر</option>
                      </select>
                    </label>
                    <button type="button" className="rounded-lg p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-40 dark:hover:bg-rose-950/30" aria-label={`حذف ${file.fileName}`}
                      disabled={isRunning} onClick={() => setFiles((current) => current.filter((item) => item.fileToken !== file.fileToken))}>
                      <Trash2 className="mx-auto h-4 w-4" />
                    </button>
                  </div>
                ))}
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-[#8b96aa]">
                  <span>{files.length.toLocaleString('fa-IR')} فایل انتخاب شده</span>
                  <span>مجموع قطعات درخواستی: {requestedPartCount.toLocaleString('fa-IR')}</span>
                </div>
              </div>
            )}
          </section>

          <section className={panelClass} aria-labelledby="nesting-settings-title">
            <div className="flex items-center gap-2">
              <Settings2 className="h-5 w-5 text-slate-400" />
              <h2 id="nesting-settings-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">تنظیمات چیدمان</h2>
            </div>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              {([
                ['sheet_width_mm', 'عرض ورق (میلی‌متر)', 1, 5000, 1],
                ['sheet_height_mm', 'طول ورق (میلی‌متر)', 1, 5000, 1],
                ['spacing_mm', 'فاصله بین قطعات (میلی‌متر)', 0, 100, 0.1],
                ['edge_margin_mm', 'حاشیه ورق (میلی‌متر)', 0, 100, 0.1],
                ['rotation_step_degrees', 'گام چرخش (درجه)', 0.1, 360, 0.1],
                ['tolerance_mm', 'دقت منحنی (میلی‌متر)', 0.001, 10, 0.001],
              ] as const).map(([key, label, min, max, step]) => (
                <label key={key} className="text-xs font-medium text-slate-600 dark:text-[#a5b0c2]">
                  {label}
                  <input data-testid={`nesting-setting-${key}`} className={fieldClass} type="number" min={min} max={max} step={step} value={settings[key]}
                    disabled={isRunning}
                    onChange={(event) => updateSetting(key, Number(event.target.value) as never)} />
                </label>
              ))}
            </div>
            <label className="mt-4 block text-xs font-medium text-slate-600 dark:text-[#a5b0c2]">
              قدرت بهینه‌سازی
              <select data-testid="nesting-optimization-effort" className={fieldClass} value={settings.max_optimization_strategies ?? 5} disabled={isRunning}
                onChange={(event) => updateSetting('max_optimization_strategies', Number(event.target.value))}>
                <option value={1}>سریع — ۱ روش</option>
                <option value={3}>متعادل — ۳ روش</option>
                <option value={5}>کیفیت بالا — ۵ روش</option>
              </select>
            </label>
            <p className="mt-3 text-xs leading-5 text-slate-500 dark:text-[#7f8b9e]">
              تنظیمات فقط روی اجرای بعدی اثر دارند. چرخش با گام دلخواه انجام می‌شود؛ حفره‌ها فقط فضای خالی قطعه‌اند و محل مجاز چیدمان نیستند.
            </p>
            <div className="mt-4 rounded-xl border border-sky-500/25 bg-sky-500/5 p-3" data-testid="nesting-layer-mapping">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-semibold text-slate-700 dark:text-[#c5ccda]">تعیین عملیات هر لایه DXF</h3>
                <span className="text-[11px] text-slate-500">{inspectingLayers ? 'در حال خواندن لایه‌ها…' : `${layerInfo.length.toLocaleString('fa-IR')} لایه شناسایی‌شده`}</span>
              </div>
              {layerInfo.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">ابتدا فایل‌های DXF را اضافه کنید تا نام لایه‌ها به‌صورت خودکار خوانده شوند.</p>
              ) : (
                <div className="mt-3 space-y-2">
                  {layerInfo.map((layer) => (
                    <div key={layer.layerName} className="grid grid-cols-[minmax(0,1fr)_minmax(145px,0.8fr)] items-center gap-3 rounded-lg bg-white/70 p-2 dark:bg-[#171d27]">
                      <div className="min-w-0">
                        <p className="truncate text-xs font-semibold text-slate-800 dark:text-[#edf0f5]" title={layer.layerName}>{layer.layerName}</p>
                        <p className="text-[10px] text-slate-500">{layer.entityCount.toLocaleString('fa-IR')} مسیر</p>
                      </div>
                      <select aria-label={`عملیات لایه ${layer.layerName}`} data-testid={`nesting-layer-operation-${layer.layerName}`} className={fieldClass} value={layerMappings[layer.layerName] ?? ''} disabled={isRunning || inspectingLayers}
                        onChange={(event) => setLayerMappings((current) => ({ ...current, [layer.layerName]: event.target.value as 'CUT' | 'VECTOR_ENGRAVE' | 'SCORE' | 'IGNORE' | '' }))}>
                        <option value="">انتخاب عملیات…</option>
                        <option value="CUT">برش (CUT)</option>
                        <option value="VECTOR_ENGRAVE">حکاکی برداری</option>
                        <option value="SCORE">اسکور / خط‌زنی</option>
                        <option value="IGNORE">نادیده گرفتن (IGNORE)</option>
                      </select>
                    </div>
                  ))}
                </div>
              )}
              <p className="mt-2 text-xs leading-5 text-slate-600 dark:text-[#a5b0c2]">عملیات از روی نام یا رنگ حدس زده نمی‌شود؛ برای اجرای چیدمان باید عملیات تمام لایه‌ها را خودت مشخص کنی. IGNORE فقط با انتخاب صریح اعمال و در گزارش ثبت می‌شود.</p>
            </div>
          </section>
        </div>

        <div className="space-y-5">
          <section className={panelClass} aria-labelledby="nesting-export-title">
            <div className="flex items-center gap-2">
              <FolderOpen className="h-5 w-5 text-slate-400" />
              <h2 id="nesting-export-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">خروجی DXF</h2>
            </div>
            <label className="mt-4 flex items-center gap-2 text-sm text-slate-700 dark:text-[#c5ccda]">
              <input data-testid="nesting-export-enabled" type="checkbox" checked={exportEnabled} disabled={isRunning} onChange={(event) => setExportEnabled(event.target.checked)} />
              پس از چیدمان، خروجی جداگانه هر ورق ساخته شود
            </label>
            {exportEnabled && (
              <div className="mt-3 space-y-3">
                <button type="button" data-testid="nesting-output-folder" className={secondaryButton} onClick={() => void chooseOutputDirectory()} disabled={isRunning}>
                  <FolderOpen className="h-4 w-4" /> انتخاب پوشه خروجی
                </button>
                <p className="text-xs text-slate-500 dark:text-[#8b96aa]">
                  {outputDirectory ? `پوشه مقصد: ${outputDirectory.directoryName}` : 'هنوز پوشه مقصد انتخاب نشده است.'}
                </p>
                <label className="block text-xs text-slate-600 dark:text-[#a5b0c2]">
                  نام پروژه خروجی
                  <input data-testid="nesting-job-name" className={fieldClass} value={jobName} maxLength={80} disabled={isRunning} onChange={(event) => setJobName(event.target.value)} />
                </label>
                <label className="block text-xs text-slate-600 dark:text-[#a5b0c2]">
                  روش نام‌گذاری لایه‌ها و رنگ‌ها
                  <select className={fieldClass} value={exportMode} disabled={isRunning} onChange={(event) => setExportMode(event.target.value as typeof exportMode)}>
                    <option value="preserve_source_layers_colors">حفظ لایه‌ها و رنگ‌های فایل اصلی</option>
                    <option value="standardized_layers">لایه استاندارد برش</option>
                  </select>
                </label>
                {exportMode === 'standardized_layers' && (
                  <div className="grid grid-cols-2 gap-3">
                    <label className="text-xs text-slate-600 dark:text-[#a5b0c2]">
                      نام لایه برش
                      <input data-testid="nesting-standard-cut-layer" className={fieldClass} value={standardCutLayer} maxLength={255} disabled={isRunning} onChange={(event) => setStandardCutLayer(event.target.value)} />
                    </label>
                    <label className="text-xs text-slate-600 dark:text-[#a5b0c2]">
                      شماره رنگ DXF (۱ تا ۲۵۵)
                      <input data-testid="nesting-standard-cut-color" className={fieldClass} type="number" min={1} max={255} step={1} value={standardCutColorIndex} disabled={isRunning} onChange={(event) => setStandardCutColorIndex(Math.max(1, Math.min(255, Number(event.target.value) || 1)))} />
                    </label>
                    <label className="col-span-2 text-xs text-slate-600 dark:text-[#a5b0c2]">
                      نام لایه خروجی حکاکی برداری
                      <input className={fieldClass} value={standardEngraveLayer} maxLength={255} disabled={isRunning} onChange={(event) => setStandardEngraveLayer(event.target.value)} />
                    </label>
                    <label className="col-span-2 text-xs text-slate-600 dark:text-[#a5b0c2]">
                      نام لایه خروجی اسکور
                      <input className={fieldClass} value={standardScoreLayer} maxLength={255} disabled={isRunning} onChange={(event) => setStandardScoreLayer(event.target.value)} />
                    </label>
                    <p className="col-span-2 text-xs text-amber-700 dark:text-amber-300">رنگ‌های استاندارد حکاکی و اسکور به‌ترتیب ۳ و ۵ هستند؛ نام لایه‌های خروجی قابل تغییر است.</p>
                  </div>
                )}
              </div>
            )}
          </section>

          <section className={panelClass} aria-labelledby="nesting-actions-title">
            <div className="flex items-center gap-2">
              <RotateCw className="h-5 w-5 text-slate-400" />
              <h2 id="nesting-actions-title" className="font-semibold text-slate-900 dark:text-[#edf0f5]">اجرای موتور چیدمان</h2>
            </div>
            <div className="mt-4 space-y-3">
              {isRunning && (
                <div className="rounded-xl bg-slate-50 p-3 dark:bg-[#171d27]" aria-live="polite">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-medium text-slate-700 dark:text-[#c5ccda]">{progress?.message ?? 'در حال پردازش…'}</span>
                    <span className="tabular-nums text-slate-500">{progressPercent.toLocaleString('fa-IR')}٪</span>
                  </div>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-[#2b3442]">
                    <div className="h-full rounded-full bg-amber-500 transition-all" style={{ width: `${progressPercent}%` }} />
                  </div>
                  <p className="mt-2 text-[11px] text-slate-500 dark:text-[#8b96aa]">مرحله: {progress?.stage ?? 'شروع'}</p>
                </div>
              )}
              {!isRunning ? (
                <button type="button" data-testid="nesting-start" className={`${primaryButton} w-full`} onClick={() => void startNesting()} disabled={busy || !files.length}>
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCw className="h-4 w-4" />}
                  شروع چیدمان واقعی
                </button>
              ) : (
                <button type="button" data-testid="nesting-cancel" className="inline-flex w-full items-center justify-center gap-2 rounded-lg border border-rose-500/30 px-4 py-2.5 text-sm font-semibold text-rose-600 hover:bg-rose-50 dark:text-rose-300 dark:hover:bg-rose-950/20" onClick={() => void cancelNesting()}>
                  <XCircle className="h-4 w-4" /> لغو عملیات
                </button>
              )}
            </div>
          </section>
        </div>
      </div>

      {liveSnapshot && (
        <section data-testid="nesting-live-preview" data-sequence={liveSnapshot.sequence} className="space-y-4" aria-live="polite">
          <div className={panelClass}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold text-slate-900 dark:text-[#edf0f5]">پیش‌نمایش زنده چیدمان</h2>
                <p className="mt-1 text-xs text-slate-500 dark:text-[#8b96aa]">
                  {isRunning ? 'پیش‌نمایش موقت در حال به‌روزرسانی' : 'آخرین پیش‌نمایش حفظ‌شده از نتیجه نهایی'} · روش {liveSnapshot.strategy} · {liveSnapshot.placed_part_count.toLocaleString('fa-IR')} از {liveSnapshot.total_part_count.toLocaleString('fa-IR')} قطعه · {liveSnapshot.sheet_count.toLocaleString('fa-IR')} ورق · {liveSnapshot.candidate_evaluations.toLocaleString('fa-IR')} موقعیت بررسی‌شده
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {isRunning && <span className="rounded-lg bg-amber-500/10 px-3 py-2 text-xs font-semibold text-amber-700 dark:text-amber-300">
                  در حال بهینه‌سازی؛ این چیدمان هنوز موقت است
                </span>}
                {isRunning && <button
                  type="button"
                  data-testid="nesting-accept-live-layout"
                  className={primaryButton}
                  disabled={acceptingLayout || acceptRequested || liveSnapshot.placed_part_count !== liveSnapshot.total_part_count}
                  onClick={() => void acceptCurrentLayout()}
                  title={liveSnapshot.placed_part_count !== liveSnapshot.total_part_count ? 'برای تأیید باید تمام قطعات روی ورق‌ها جا شده باشند.' : 'همین چیدمان قابل‌مشاهده را تأیید و منجمد کن.'}
                >
                  <CheckCircle2 className="h-4 w-4" />
                  {acceptingLayout || acceptRequested ? 'در حال تثبیت…' : 'تأیید همین چیدمان'}
                </button>}
              </div>
            </div>
            {isRunning && liveSnapshot.placed_part_count !== liveSnapshot.total_part_count && (
              <p className="mt-2 text-xs text-slate-500 dark:text-[#8b96aa]">
                تأیید پس از قرارگیری همه قطعات فعال می‌شود؛ {liveSnapshot.placed_part_count.toLocaleString('fa-IR')} از {liveSnapshot.total_part_count.toLocaleString('fa-IR')} قطعه چیده شده است.
              </p>
            )}
            <div className="mt-4 grid gap-4 xl:grid-cols-2">
              {liveSnapshot.sheets.map((sheet) => (
                <article key={sheet.sheet_index} className="rounded-xl border border-slate-200 p-3 dark:border-[#343d4b]">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900 dark:text-[#edf0f5]">ورق {sheet.sheet_index + 1}</h3>
                    <span className="text-xs text-slate-500 dark:text-[#8b96aa]">
                      {sheet.parts.length.toLocaleString('fa-IR')} قطعه · بهره‌برداری {formatPercent(100 - sheet.waste_percent)} · پرت {formatPercent(sheet.waste_percent)}
                    </span>
                  </div>
                  <div className="mt-3 h-64">
                    <SheetPreview parts={sheet.parts} sheetBounds={sheet.usable_bounds} />
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>
      )}

      {result && (
        <section data-testid="nesting-result" className="space-y-4" aria-labelledby="nesting-result-title">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 id="nesting-result-title" className="text-lg font-bold text-slate-900 dark:text-[#edf0f5]">نتیجه چیدمان</h2>
              <p className="mt-1 text-xs text-slate-500 dark:text-[#8b96aa]">ارزیابی {formatArea(result.candidate_evaluations)} موقعیت؛ {result.placed_part_count.toLocaleString('fa-IR')} قطعه از {result.part_count.toLocaleString('fa-IR')} قطعه</p>
            </div>
            {result.complete ? <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-600"><CheckCircle2 className="h-4 w-4" /> اعتبارسنجی کامل</span> : <span className="inline-flex items-center gap-1 text-xs font-semibold text-amber-600"><AlertTriangle className="h-4 w-4" /> نتیجه ناقص</span>}
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            {[
              ['تعداد ورق', result.sheets.length.toLocaleString('fa-IR')],
              ['تعداد قطعه چیده‌شده', result.placed_part_count.toLocaleString('fa-IR')],
              ['پرت سطح ورق', formatPercent(aggregateWaste)],
            ].map(([label, value]) => (
              <div key={label} className={panelClass}>
                <p className="text-xs text-slate-500 dark:text-[#8b96aa]">{label}</p>
                <p className="mt-2 text-xl font-bold tabular-nums text-slate-900 dark:text-[#edf0f5]">{value}</p>
              </div>
            ))}
          </div>

          {result.unplaced_parts.length > 0 && (
            <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-4">
              <h3 className="text-sm font-semibold text-amber-800 dark:text-amber-300">قطعاتی که در ورق‌ها جا نشدند</h3>
              <ul className="mt-2 space-y-1 text-xs text-amber-800 dark:text-amber-200">
                {result.unplaced_parts.map((item) => <li key={item.part_index}>قطعه {item.part_index + 1}: {item.message}</li>)}
              </ul>
            </div>
          )}
          {result.layout_diagnostics.length > 0 && (
            <div className="rounded-xl border border-rose-500/25 bg-rose-500/5 p-4">
              <h3 className="text-sm font-semibold text-rose-700 dark:text-rose-300">خطاهای اعتبارسنجی</h3>
              <ul className="mt-2 space-y-1 text-xs text-rose-700 dark:text-rose-200">
                {result.layout_diagnostics.map((item, index) => <li key={index}>ورق {item.sheet_index + 1}: {item.message}</li>)}
              </ul>
            </div>
          )}

          <div className="grid gap-4 xl:grid-cols-2">
            {result.sheets.map((sheet) => (
              <article data-testid={`nesting-sheet-${sheet.sheet_index}`} key={sheet.sheet_index} className={panelClass}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-semibold text-slate-900 dark:text-[#edf0f5]">ورق {sheet.sheet_index + 1}</h3>
                  <span className="text-xs text-slate-500 dark:text-[#8b96aa]">{sheet.parts.length.toLocaleString('fa-IR')} قطعه · پرت {formatPercent(sheet.waste_percent)}</span>
                </div>
                <div data-testid={`nesting-sheet-preview-${sheet.sheet_index}`} className="mt-3 h-64">
                  <SheetPreview parts={sheet.parts} sheetBounds={sheet.usable_bounds} />
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-lg bg-slate-50 p-3 dark:bg-[#171d27]">
                    <p className="text-slate-500 dark:text-[#8b96aa]">سطح مفید</p>
                    <p className="mt-1 font-semibold text-slate-800 dark:text-[#edf0f5]">{formatArea(sheet.usable_area_mm2)} mm²</p>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3 dark:bg-[#171d27]">
                    <p className="text-slate-500 dark:text-[#8b96aa]">سطح مصرفی قطعات</p>
                    <p className="mt-1 font-semibold text-slate-800 dark:text-[#edf0f5]">{formatArea(sheet.material_area_mm2)} mm²</p>
                  </div>
                </div>
                {result.export?.sheets.find((item) => item.sheet_index === sheet.sheet_index) && (
                  <p className="mt-3 flex items-center gap-2 text-xs text-emerald-700 dark:text-emerald-300">
                    <CheckCircle2 className="h-4 w-4" />
                    خروجی تأییدشده: {result.export.sheets.find((item) => item.sheet_index === sheet.sheet_index)?.file_name}
                  </p>
                )}
              </article>
            ))}
          </div>
          {result.export_skipped_reason && (
            <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-4 text-sm text-amber-800 dark:text-amber-200" role="status">
              {result.export_skipped_reason}
            </div>
          )}
          {result.export_error && (
            <div className="rounded-xl border border-rose-500/25 bg-rose-500/5 p-4 text-sm text-rose-700 dark:text-rose-200" role="alert">
              چیدمان معتبر است، اما خروجی DXF ذخیره نشد: {result.export_error}
            </div>
          )}
          {result.export && (
            <div data-testid="nesting-export-success" className="flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-4 text-sm text-emerald-700 dark:text-emerald-300">
              <ArrowDownToLine className="mt-0.5 h-4 w-4 shrink-0" />
              {result.export.sheets.length.toLocaleString('fa-IR')} فایل DXF پس از بازخوانی و اعتبارسنجی مجدد ذخیره شد؛ فایل فهرست: {result.export.manifest_file}
            </div>
          )}
        </section>
      )}
    </section>
  );
}
