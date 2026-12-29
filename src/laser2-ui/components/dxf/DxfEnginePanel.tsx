import { useEffect, useMemo, useState } from 'react';
import { AlertCircle, CheckCircle2, FileCode2, Loader2, RefreshCw } from 'lucide-react';
import { analyzeDxf, listProfiles, pickDxfFile, previewDxf, saveProfile, type DxfPreviewReport, type PersistentProfile } from '../../services/desktopApi';
import { DxfCanvas } from './DxfCanvas';
import type { DxfLayerType, DxfSampleFile } from '../../types/lasercalc';
import { formatDurationFromSeconds, formatNumber, formatToman } from '../../utils/formatters';

type Operation = 'cut' | 'vector_engrave' | 'score' | 'ignore';
interface LayerLength { layer: string; path_count: number; total_length_drawing_units: number; total_length_mm: number | null }
interface DxfReport {
  file_name: string;
  dxf_version: string;
  unit: { code: number; name: string | null; millimeters_per_unit: number | null; is_resolved: boolean };
  entity_count: number;
  measured_path_count: number;
  total_length_mm: number | null;
  by_layer: LayerLength[];
  warnings: string[];
  operation_summary?: { unassigned_layers: string[]; by_operation: Array<{operation:string;path_count:number;total_length_mm:number|null}> };
}
const OPERATION_LABELS: Record<Operation, string> = {
  cut: 'برش', vector_engrave: 'حکاکی برداری', score: 'خط‌اندازی', ignore: 'نادیده‌گرفتن',
};
const UNIT_OPTIONS = [
  { value: 1, label: 'اینچ' }, { value: 2, label: 'فوت' }, { value: 4, label: 'میلی‌متر' },
  { value: 5, label: 'سانتی‌متر' }, { value: 6, label: 'متر' },
];
export function DxfEnginePanel() {
  const [filePath, setFilePath] = useState('');
  const [report, setReport] = useState<DxfReport | null>(null);
  const [preview, setPreview] = useState<DxfPreviewReport | null>(null);
  const [previewError, setPreviewError] = useState('');
  const [visibleLayers, setVisibleLayers] = useState<Record<DxfLayerType, boolean>>({ cut: true, engrave: true, score: true, ignore: true });
  const [layerMapping, setLayerMapping] = useState<Record<string, Operation>>({});
  const [unitOverrideCode, setUnitOverrideCode] = useState<number | undefined>();
  const [pricePerMeter, setPricePerMeter] = useState(0);
  const [cutSpeed, setCutSpeed] = useState(22);
  const [engraveSpeed, setEngraveSpeed] = useState(300);
  const [activeMachineProfile, setActiveMachineProfile] = useState<PersistentProfile | null>(null);
  const [pricingSaved, setPricingSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    void listProfiles('machine').then((profiles) => {
      if (cancelled) return;
      const selected = profiles.find((profile) => profile.isDefault) ?? profiles[0];
      if (!selected) return;
      setActiveMachineProfile(selected);
      const payload = selected.payload;
      setCutSpeed(Math.max(1, Number(payload.cutSpeedMmPerSec ?? 22) || 22));
      setEngraveSpeed(Math.max(10, Number(payload.engraveSpeedMmPerSec ?? 300) || 300));
      setPricePerMeter(Math.max(0, Number(payload.laserRateTomanPerMeter ?? 0) || 0));
    }).catch((cause) => {
      if (!cancelled) setError(cause instanceof Error ? cause.message : 'پروفایل دستگاه بارگذاری نشد.');
    });
    return () => { cancelled = true; };
  }, []);

  const saveMachinePricing = async () => {
    if (!activeMachineProfile) {
      setError('برای ذخیره تعرفه، ابتدا یک دستگاه در بخش مدیریت دستگاه‌ها ثبت کن.');
      return;
    }
    setBusy(true);
    setError('');
    setPricingSaved(false);
    try {
      const updated: PersistentProfile = {
        ...activeMachineProfile,
        payload: {
          ...activeMachineProfile.payload,
          cutSpeedMmPerSec: cutSpeed,
          engraveSpeedMmPerSec: engraveSpeed,
          laserRateTomanPerMeter: pricePerMeter,
        },
      };
      await saveProfile(updated);
      setActiveMachineProfile(updated);
      window.dispatchEvent(new Event('lasercalc:profiles-updated'));
      setPricingSaved(true);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'ذخیره تعرفه دستگاه ناموفق بود.');
    } finally {
      setBusy(false);
    }
  };

  const analyze = async (path = filePath, mapping = layerMapping, unit = unitOverrideCode, refreshPreview = true) => {
    if (!path) return;
    setBusy(true); setError('');
    try {
      const result = await analyzeDxf<DxfReport>({
        filePath: path,
        ...(unit === undefined ? {} : { unitOverrideCode: unit }),
        ...(Object.keys(mapping).length ? { layerMapping: mapping } : {}),
      });
      setReport(result);
      if (refreshPreview) {
        try {
          setPreview(await previewDxf(path, unit));
          setPreviewError('');
        } catch (previewCause) {
          setPreview(null);
          setPreviewError(previewCause instanceof Error ? previewCause.message : 'پیش‌نمایش DXF در دسترس نیست.');
        }
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'تحلیل فایل DXF ناموفق بود.');
      setReport(null);
      setPreview(null);
    } finally { setBusy(false); }
  };

  const chooseFile = async () => {
    try {
      setError('');
      const path = await pickDxfFile();
      if (!path) return;
      setFilePath(path);
      setReport(null);
      setPreview(null);
      setPreviewError('');
      setLayerMapping({});
      setUnitOverrideCode(undefined);
      await analyze(path, {}, undefined);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'انتخاب فایل ناموفق بود.');
    }
  };

  const totals = useMemo(() => {
    const result = { cut: 0, vector_engrave: 0, score: 0 };
    if (!report) return result;
    for (const layer of report.by_layer) {
      const operation = layerMapping[layer.layer];
      if (operation && operation !== 'ignore' && layer.total_length_mm !== null) {
        result[operation] += layer.total_length_mm;
      }
    }
    return result;
  }, [report, layerMapping]);
  const drawingUnitTotals = useMemo(() => {
    const result = { cut: 0, vector_engrave: 0, score: 0 };
    if (!report) return result;
    for (const layer of report.by_layer) {
      const operation = layerMapping[layer.layer];
      if (operation && operation !== 'ignore') result[operation] += layer.total_length_drawing_units;
    }
    return result;
  }, [report, layerMapping]);

  const canvasFile = useMemo<DxfSampleFile | null>(() => {
    if (!preview?.bounds || preview.paths.length === 0) return null;
    const bounds = preview.bounds;
    const scale = preview.unit.is_resolved ? (preview.unit.millimeters_per_unit ?? 1) : 1;
    const width = Math.max((bounds.max_x - bounds.min_x) * scale, 1);
    const height = Math.max((bounds.max_y - bounds.min_y) * scale, 1);
    const paths = preview.paths.map((path, index) => {
      const operation = layerMapping[path.layer];
      const layer: DxfLayerType = operation === 'cut'
        ? 'cut'
        : operation === 'vector_engrave'
          ? 'engrave'
          : operation === 'score'
            ? 'score'
            : 'ignore';
      const d = path.points.map((point, pointIndex) => {
        const x = (point[0] - bounds.min_x) * scale;
        const y = (bounds.max_y - point[1]) * scale;
        return `${pointIndex === 0 ? 'M' : 'L'} ${x} ${y}`;
      }).join(' ') + (path.closed ? ' Z' : '');
      return {
        id: `${path.source_index}-${path.handle ?? index}-${path.instance_path.join('.')}`,
        layer,
        d,
        lengthMm: 0,
      };
    });
    return {
      id: filePath,
      fileName: preview.file_name,
      title: preview.file_name,
      widthMm: width,
      heightMm: height,
      cutLengthMm: preview.unit.is_resolved ? totals.cut : drawingUnitTotals.cut,
      engraveLengthMm: preview.unit.is_resolved ? totals.vector_engrave : drawingUnitTotals.vector_engrave,
      scoreLengthMm: preview.unit.is_resolved ? totals.score : drawingUnitTotals.score,
      entityCount: report?.entity_count ?? 0,
      unitLabel: preview.unit.is_resolved ? 'mm' : (preview.unit.name ?? 'واحد نقشه'),
      unitResolved: preview.unit.is_resolved,
      paths,
    };
  }, [preview, layerMapping, filePath, report, totals, drawingUnitTotals]);

  const unitsReady = Boolean(report?.unit.is_resolved && report.total_length_mm !== null);
  const totalMappedMm = totals.cut + totals.vector_engrave + totals.score;
  const price = Math.round((totalMappedMm / 1000) * Math.max(0, pricePerMeter));
  const estimatedSeconds = (totals.cut + totals.score) / Math.max(1, cutSpeed)
    + totals.vector_engrave / Math.max(10, engraveSpeed);

  const changeMapping = (layer: string, operation: Operation) => {
    const next = { ...layerMapping, [layer]: operation };
    setLayerMapping(next);
    if (filePath) void analyze(filePath, next, unitOverrideCode, false);
  };
  const changeUnit = (value: string) => {
    const next = value ? Number(value) : undefined;
    setUnitOverrideCode(next);
    if (filePath) void analyze(filePath, layerMapping, next);
  };

  return (
    <section data-testid="dxf-engine-panel" className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-[#252c38] dark:bg-[#141820]">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-semibold"><FileCode2 className="h-4 w-4 text-amber-500" />تحلیل واقعی فایل DXF</h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-[#8b96aa]">پردازش با موتور Python دسکتاپ؛ بدون تغییر یا چیدمان مجدد فایل</p>
        </div>
        <button data-testid="dxf-pick-file" type="button" onClick={chooseFile} disabled={busy} className="inline-flex h-9 items-center gap-2 rounded-lg bg-amber-600 px-3 text-xs font-medium text-white hover:bg-amber-700 disabled:opacity-60">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileCode2 className="h-4 w-4" />}
          انتخاب و تحلیل DXF
        </button>
      </div>

      {filePath && <p className="break-all rounded-lg bg-slate-50 p-3 text-xs text-slate-600 dark:bg-[#0f131a] dark:text-slate-300" dir="ltr">{filePath}</p>}
      {error && <div role="alert" className="flex items-start gap-2 rounded-lg border border-rose-300/50 bg-rose-500/5 p-3 text-xs text-rose-600 dark:text-rose-300"><AlertCircle className="h-4 w-4 shrink-0" />{error}</div>}

      {report && <>
        {canvasFile && <div data-testid="dxf-preview-canvas"><DxfCanvas file={canvasFile} visibleLayers={visibleLayers} onToggleLayer={(layer) => setVisibleLayers((current) => ({ ...current, [layer]: !current[layer] }))} /></div>}
        {previewError && <p role="status" className="text-xs text-amber-600 dark:text-amber-300">پیش‌نمایش: {previewError}</p>}
        {preview?.truncated && <p className="text-xs text-amber-600 dark:text-amber-300">پیش‌نمایش به‌دلیل محدودیت ایمنی، بخشی از مسیرها را نمایش می‌دهد.</p>}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Metric label="تعداد المان‌ها" value={formatNumber(report.entity_count)} />
          <Metric label="مسیرهای اندازه‌گیری‌شده" value={formatNumber(report.measured_path_count)} />
          <Metric label="نسخه DXF" value={report.dxf_version} />
          <Metric label="واحد فایل" value={report.unit.name ?? 'نامشخص'} />
        </div>

        {!unitsReady && <div className="rounded-lg border border-amber-400/40 bg-amber-500/5 p-3">
          <p className="text-xs text-amber-700 dark:text-amber-300">واحد فایل مشخص نیست؛ برای تبدیل طول‌ها به میلی‌متر، واحد واقعی نقشه را انتخاب کن. تا آن زمان قیمت و زمان فیزیکی محاسبه نمی‌شود.</p>
          <select aria-label="واحد فایل DXF" value={unitOverrideCode ?? ''} onChange={e => changeUnit(e.target.value)} className="mt-2 h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm dark:border-[#2b3342] dark:bg-[#0f131a]">
            <option value="">انتخاب واحد نقشه…</option>
            {UNIT_OPTIONS.map(unit => <option key={unit.value} value={unit.value}>{unit.label}</option>)}
          </select>
        </div>}

        <div>
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-xs font-semibold">تعیین نوع عملیات هر لایه</h3>
            <span className="text-[11px] text-slate-500">هیچ لایه‌ای خودکار برش یا حکاکی فرض نمی‌شود.</span>
          </div>
          <div className="space-y-2">
            {report.by_layer.map(layer => <div key={layer.layer} className="grid grid-cols-1 items-center gap-2 rounded-lg bg-slate-50 p-3 dark:bg-[#0f131a] sm:grid-cols-[1fr_150px_110px]">
              <div className="min-w-0"><p className="truncate text-xs font-medium" dir="auto">{layer.layer}</p><p className="mt-1 text-[11px] text-slate-500">{formatNumber(layer.path_count)} مسیر</p></div>
              <select aria-label={`عملیات لایه ${layer.layer}`} value={layerMapping[layer.layer] ?? ''} onChange={e => changeMapping(layer.layer, e.target.value as Operation)} className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-xs dark:border-[#2b3342] dark:bg-[#141820]">
                <option value="">تعیین‌نشده</option>
                {(Object.keys(OPERATION_LABELS) as Operation[]).map(op => <option key={op} value={op}>{OPERATION_LABELS[op]}</option>)}
              </select>
              <span className="text-xs tabular-nums text-slate-600 dark:text-slate-300">{layer.total_length_mm === null ? 'واحد نامشخص' : `${formatNumber(layer.total_length_mm / 1000, 2)} متر`}</span>
            </div>)}
          </div>
        </div>

        {unitsReady && <div className="space-y-3 border-t border-slate-200 pt-4 dark:border-[#252c38]">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="text-xs">سرعت برش (mm/s)<input type="number" min="1" value={cutSpeed} onChange={e => setCutSpeed(Math.max(1, Number(e.target.value) || 1))} className="mt-1 h-9 w-full rounded-lg border border-slate-200 bg-white px-3 font-mono dark:border-[#2b3342] dark:bg-[#0f131a]" /></label>
            <label className="text-xs">سرعت حکاکی برداری (mm/s)<input type="number" min="10" value={engraveSpeed} onChange={e => setEngraveSpeed(Math.max(10, Number(e.target.value) || 10))} className="mt-1 h-9 w-full rounded-lg border border-slate-200 bg-white px-3 font-mono dark:border-[#2b3342] dark:bg-[#0f131a]" /></label>
            <label className="text-xs sm:col-span-2">قیمت هر متر (تومان)<input type="number" min="0" value={pricePerMeter} onChange={e => setPricePerMeter(Math.max(0, Number(e.target.value) || 0))} className="mt-1 h-9 w-full rounded-lg border border-slate-200 bg-white px-3 font-mono dark:border-[#2b3342] dark:bg-[#0f131a]" /></label>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[11px] text-slate-500">{activeMachineProfile ? `تعرفه و سرعت‌ها از دستگاه «${activeMachineProfile.name}» قابل ذخیره است.` : 'برای ذخیره دائمی سرعت و تعرفه، ابتدا دستگاه را در بخش مدیریت دستگاه‌ها ثبت کن.'}</p>
            <button type="button" data-testid="dxf-save-pricing" onClick={() => void saveMachinePricing()} disabled={busy || !activeMachineProfile} className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 disabled:opacity-50 dark:border-[#344052] dark:text-slate-200">ذخیره در پروفایل دستگاه</button>
          </div>
          {pricingSaved && <p role="status" className="text-xs text-emerald-600 dark:text-emerald-400">تنظیمات قیمت و سرعت در SQLite ذخیره شد.</p>}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Metric label="طول عملیات انتخاب‌شده" value={`${formatNumber(totalMappedMm / 1000, 2)} متر`} />
            <Metric label="زمان تقریبی ساده" value={formatDurationFromSeconds(estimatedSeconds)} />
            <Metric label="قیمت خدمات لیزر" value={formatToman(price)} />
          </div>
          <p className="text-[11px] text-slate-500">زمان بالا فقط تقسیم طول مسیر بر سرعت تنظیم‌شده است؛ شتاب، جابه‌جایی بین مسیرها، مکث سوراخ‌کاری و تنظیمات کنترلر را لحاظ نمی‌کند.</p>
        </div>}

        {report.warnings.length > 0 && <div className="rounded-lg bg-amber-500/5 p-3 text-xs text-amber-700 dark:text-amber-300"><p className="mb-1 font-semibold">هشدارهای موتور تحلیل</p><ul className="list-disc space-y-1 ps-5">{report.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul></div>}
        <div className="flex items-center gap-2 text-[11px] text-emerald-600 dark:text-emerald-400"><CheckCircle2 className="h-4 w-4" />گزارش از موتور واقعی DXF دریافت شد.</div>
        <button type="button" onClick={() => void analyze()} disabled={busy} className="inline-flex items-center gap-2 text-xs text-slate-500 hover:text-slate-900 dark:hover:text-white"><RefreshCw className="h-3.5 w-3.5" />تحلیل مجدد</button>
      </>}
      {!report && !error && !busy && <p className="rounded-lg border border-dashed border-slate-300 p-5 text-center text-xs text-slate-500 dark:border-[#323b4b]">هنوز فایلی تحلیل نشده است. برای شروع، یک فایل DXF از سیستم انتخاب کن.</p>}
    </section>
  );
}
function Metric({ label, value }: { label: string; value: string }) {
  return <div className="rounded-lg bg-slate-50 p-3 dark:bg-[#0f131a]"><p className="text-[11px] text-slate-500">{label}</p><p className="mt-1 text-sm font-semibold tabular-nums">{value}</p></div>;
}
