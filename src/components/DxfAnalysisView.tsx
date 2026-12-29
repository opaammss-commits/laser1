import { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, FileCode2, FolderOpen, RefreshCw } from 'lucide-react';
import { formatUiNumber } from '../lib/formatters';
import { mapMachineProfilePayload, mapMaterialProfilePayload } from '../lib/dxfProfiles';
import type { DxfAnalysisResponse } from '../../packages/contracts/generated/contracts';

interface PersistentProfile {
  id: string;
  category: 'machine' | 'material';
  name: string;
  payload: Record<string, unknown>;
  isDefault: boolean;
}

interface DxfUnitSummary {
  code: number;
  name: string | null;
  millimeters_per_unit: number | null;
  is_resolved: boolean;
}

interface DxfLayerSummary {
  name: string;
  color: number;
  is_off: boolean;
  is_frozen: boolean;
  is_locked: boolean;
}

interface DxfLayerLengthSummary {
  layer: string;
  path_count: number;
  total_length_drawing_units: number;
  total_length_mm: number | null;
}

interface DxfOperationSummary {
  layer_mapping: Record<string, string>;
  assigned_layers: string[];
  unassigned_layers: string[];
  by_operation: Array<{
    operation: string;
    path_count: number;
    total_length_drawing_units: number;
    total_length_mm: number | null;
  }>;
}

interface DxfPreviewPath {
  source_index: number;
  handle: string | null;
  entity_type: string;
  layer: string;
  instance_path: string[];
  closed: boolean;
  points: [number, number][];
}

interface DxfPreviewResponse {
  preview_version: string;
  file_name: string;
  unit: { code: number; name: string | null; millimeters_per_unit: number | null; is_resolved: boolean };
  coordinate_space: 'WCS_XY';
  tolerance_drawing_units: number;
  path_count: number;
  point_count: number;
  truncated: boolean;
  bounds: { min_x: number; min_y: number; max_x: number; max_y: number } | null;
  paths: DxfPreviewPath[];
  warnings: string[];
}

interface DxfVectorTimeEstimate {
  model: string;
  total_classified_paths: number;
  estimated_paths: number;
  total_motion_seconds: number;
  total_overhead_seconds: number;
  total_estimated_seconds: number;
  by_operation: Array<{
    operation: string;
    path_count: number;
    total_seconds: number;
  }>;
  warnings: string[];
}

interface RasterTimeEstimateSummary {
  model: string;
  width_mm: number;
  height_mm: number;
  line_interval_mm: number;
  scan_line_count: number;
  scan_distance_mm: number;
  return_distance_mm: number;
  scan_motion_seconds: number;
  return_motion_seconds: number;
  line_step_seconds: number;
  overhead_seconds: number;
  total_estimated_seconds: number;
  warnings: string[];
}

type DxfAnalysisSummary = Omit<DxfAnalysisResponse, 'unit' | 'layers' | 'by_layer'> & {
  unit: DxfUnitSummary;
  layers: DxfLayerSummary[];
  by_layer: DxfLayerLengthSummary[];
  operation_summary?: DxfOperationSummary | null;
  vector_time_estimate?: DxfVectorTimeEstimate | null;
};
const OPERATION_LABELS: Record<string, string> = {
  cut: 'برش',
  vector_engrave: 'حکاکی برداری',
  score: 'خط‌اندازی / مارک',
  ignore: 'نادیده گرفتن',
};

const UNIT_OPTIONS = [
  { code: '4', label: 'میلی‌متر (mm)' },
  { code: '5', label: 'سانتی‌متر (cm)' },
  { code: '6', label: 'متر (m)' },
  { code: '1', label: 'اینچ (in)' },
];

type TauriInvoke = <T>(command: string, args?: Record<string, unknown>) => Promise<T>;

function getInvoke(): TauriInvoke {
  const core = window.__TAURI__?.core;
  if (!core?.invoke) {
    throw new Error('ارتباط با محیط دسکتاپ Tauri در دسترس نیست.');
  }
  return core.invoke.bind(core) as TauriInvoke;
}

function DxfGeometryPreview({ preview }: { preview: DxfPreviewResponse }) {
  const bounds = preview.bounds;
  if (!bounds || preview.paths.length === 0) {
    return <div className="rounded-lg border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">هندسه دوبعدی قابل نمایش در این فایل پیدا نشد.</div>;
  }
  const width = Math.max(bounds.max_x - bounds.min_x, 1e-6);
  const height = Math.max(bounds.max_y - bounds.min_y, 1e-6);
  const padding = Math.max(width, height) * 0.04 || 1;
  const viewBox = (bounds.min_x - padding) + " " + (bounds.min_y - padding) + " " + (width + padding * 2) + " " + (height + padding * 2);
  const flipY = bounds.min_y + bounds.max_y;
  return (
    <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-950 p-3 dark:border-slate-700">
      <svg data-testid="dxf-preview-svg" role="img" aria-label="پیش‌نمایش هندسه دوبعدی فایل DXF" viewBox={viewBox} className="h-72 w-full" preserveAspectRatio="xMidYMid meet">
        <g transform={"translate(0 " + flipY + ") scale(1 -1)"}>
          {preview.paths.map((item, index) => {
            const points = item.points.map(([x, y]) => x + "," + y).join(" ");
            const key = (item.handle ?? item.source_index) + "-" + index;
            return item.closed
              ? <polygon key={key} points={points} fill="none" stroke="#fb923c" strokeWidth={Math.max(width, height) * 0.0015} vectorEffect="non-scaling-stroke" />
              : <polyline key={key} points={points} fill="none" stroke="#fb923c" strokeWidth={Math.max(width, height) * 0.0015} vectorEffect="non-scaling-stroke" />;
          })}
        </g>
      </svg>
    </div>
  );
}

export function DxfAnalysisView() {
  const [filePath, setFilePath] = useState<string | null>(null);
  const [machineProfiles, setMachineProfiles] = useState<PersistentProfile[]>([]);
  const [materialProfiles, setMaterialProfiles] = useState<PersistentProfile[]>([]);
  const [selectedMachineProfileId, setSelectedMachineProfileId] = useState('');
  const [selectedMaterialProfileId, setSelectedMaterialProfileId] = useState('');
  const [profilesLoading, setProfilesLoading] = useState(true);
  const [profilesError, setProfilesError] = useState<string | null>(null);
  const [report, setReport] = useState<DxfAnalysisSummary | null>(null);
  const [preview, setPreview] = useState<DxfPreviewResponse | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [unitOverrideCode, setUnitOverrideCode] = useState('4');
  const [layerMapping, setLayerMapping] = useState<Record<string, string>>({});
  const [vectorSpeeds, setVectorSpeeds] = useState<Record<string, string>>({});
  const [passCounts, setPassCounts] = useState<Record<string, string>>({});
  const [pierceDelays, setPierceDelays] = useState<Record<string, string>>({});
  const [operationCalibration, setOperationCalibration] = useState<Record<string, string>>({});
  const [acceleration, setAcceleration] = useState('');
  const [pathStartOverhead, setPathStartOverhead] = useState('0');
  const [calibrationFactor, setCalibrationFactor] = useState('1');
  const [rasterWidthPixels, setRasterWidthPixels] = useState('');
  const [rasterHeightPixels, setRasterHeightPixels] = useState('');
  const [rasterDpiX, setRasterDpiX] = useState('');
  const [rasterDpiY, setRasterDpiY] = useState('');
  const [rasterScanSpeed, setRasterScanSpeed] = useState('');
  const [rasterRapidSpeed, setRasterRapidSpeed] = useState('');
  const [rasterAcceleration, setRasterAcceleration] = useState('');
  const [rasterOverscan, setRasterOverscan] = useState('0');
  const [rasterBidirectional, setRasterBidirectional] = useState(true);
  const [rasterPassCount, setRasterPassCount] = useState('1');
  const [rasterLineOverhead, setRasterLineOverhead] = useState('0');
  const [rasterCalibration, setRasterCalibration] = useState('1');
  const [rasterEstimate, setRasterEstimate] = useState<RasterTimeEstimateSummary | null>(null);
  const [rasterBusy, setRasterBusy] = useState(false);
  const [rasterError, setRasterError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function analyze(
    path: string,
    overrideCode?: number,
    mapping?: Record<string, string>,
    vectorProfile?: Record<string, unknown>,
  ) {
    setBusy(true);
    setError(null);
    try {
      const invoke = getInvoke();
      const args: Record<string, unknown> = { filePath: path };
      if (overrideCode !== undefined) args.unitOverrideCode = overrideCode;
      if (mapping !== undefined) args.layerMapping = mapping;
      if (vectorProfile !== undefined) args.vectorMachineProfile = vectorProfile;
      const result = await invoke<DxfAnalysisSummary>('analyze_dxf', args);
      setReport(result);
      setPreview(null);
      setPreviewError(null);
      try {
        const geometry = await invoke<DxfPreviewResponse>('preview_dxf', {
          filePath: path,
          ...(overrideCode !== undefined ? { unitOverrideCode: overrideCode } : {}),
        });
        setPreview(geometry);
      } catch (previewCause) {
        setPreviewError(previewCause instanceof Error ? previewCause.message : String(previewCause));
      }
      if (result.operation_summary) {
        setLayerMapping(result.operation_summary.layer_mapping);
        setPassCounts((current) => Object.fromEntries(
          result.operation_summary!.by_operation.map((item) => [
            item.operation,
            current[item.operation] ?? '1',
          ]),
        ));
        setPierceDelays((current) => Object.fromEntries(
          result.operation_summary!.by_operation.map((item) => [
            item.operation,
            current[item.operation] ?? '0',
          ]),
        ));
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
      setReport(null);
    } finally {
      setBusy(false);
    }
  }

  function applyMachineProfile(profile: PersistentProfile) {
    const values = mapMachineProfilePayload(profile.payload);
    setAcceleration(values.acceleration);
    setPathStartOverhead(values.pathStartOverhead);
    setCalibrationFactor(values.calibrationFactor);
    setOperationCalibration(values.operationCalibration);
  }

  function applyMaterialProfile(profile: PersistentProfile) {
    const values = mapMaterialProfilePayload(profile.payload);
    setVectorSpeeds(values.vectorSpeeds);
    setPassCounts(values.passCounts);
    setPierceDelays(values.pierceDelays);
  }

  useEffect(() => {
    let active = true;
    setProfilesLoading(true);
    Promise.all([
      getInvoke()<PersistentProfile[]>('list_profiles', { category: 'machine' }),
      getInvoke()<PersistentProfile[]>('list_profiles', { category: 'material' }),
    ]).then(([machines, materials]) => {
      if (!active) return;
      setMachineProfiles(machines);
      setMaterialProfiles(materials);
      const machine = machines.find((item) => item.isDefault) ?? machines[0];
      const material = materials.find((item) => item.isDefault) ?? materials[0];
      if (machine) {
        setSelectedMachineProfileId(machine.id);
        applyMachineProfile(machine);
      }
      if (material) {
        setSelectedMaterialProfileId(material.id);
        applyMaterialProfile(material);
      }
    }).catch((cause: unknown) => {
      if (active) setProfilesError(cause instanceof Error ? cause.message : String(cause));
    }).finally(() => {
      if (active) setProfilesLoading(false);
    });
    return () => { active = false; };
  }, []);

  async function chooseFile() {
    setBusy(true);
    setError(null);
    try {
      const invoke = getInvoke();
      // The debug-only hook keeps WebView2 E2E tests independent from native file dialogs.
      // Vite replaces import.meta.env.DEV with false in production builds.
      const testPath = import.meta.env.DEV
        ? window.__LASERCALC_E2E__?.consumeDxfPath?.()
        : null;
      const selectedPath = testPath ?? await invoke<string | null>('pick_dxf_file');
      if (!selectedPath) return;
      setFilePath(selectedPath);
      setReport(null);
      setLayerMapping({});
      // Keep profile/manual estimator inputs when loading another drawing.
      await analyze(selectedPath);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setBusy(false);
    }
  }

  async function estimateRaster() {
    setRasterBusy(true);
    setRasterError(null);
    try {
      const invoke = getInvoke();
      const result = await invoke<RasterTimeEstimateSummary>('estimate_raster_time', {
        job: {
          width_pixels: Number(rasterWidthPixels),
          height_pixels: Number(rasterHeightPixels),
          dpi_x: Number(rasterDpiX),
          dpi_y: Number(rasterDpiY),
        },
        profile: {
          scan_speed_mm_per_min: Number(rasterScanSpeed) * 60,
          rapid_speed_mm_per_min: Number(rasterRapidSpeed) * 60,
          acceleration_mm_per_s2: Number(rasterAcceleration),
          overscan_mm: Number(rasterOverscan),
          bidirectional: rasterBidirectional,
          pass_count: Number(rasterPassCount),
          line_start_overhead_seconds: Number(rasterLineOverhead),
          calibration_factor: Number(rasterCalibration),
        },
      });
      setRasterEstimate(result);
    } catch (cause) {
      setRasterError(cause instanceof Error ? cause.message : String(cause));
      setRasterEstimate(null);
    } finally {
      setRasterBusy(false);
    }
  }

  const unitLabel = report?.unit.is_resolved
    ? report.unit.name ?? 'واحد مشخص'
    : 'واحد نامشخص';
  const mappedOperations = report?.operation_summary?.by_operation ?? [];
  const canEstimateRasterTime = Boolean(
    Number.isInteger(Number(rasterWidthPixels))
    && Number(rasterWidthPixels) > 0
    && Number.isInteger(Number(rasterHeightPixels))
    && Number(rasterHeightPixels) > 0
    && Number.isFinite(Number(rasterDpiX))
    && Number(rasterDpiX) > 0
    && Number.isFinite(Number(rasterDpiY))
    && Number(rasterDpiY) > 0
    && Number.isFinite(Number(rasterScanSpeed))
    && Number(rasterScanSpeed) > 0
    && Number.isFinite(Number(rasterRapidSpeed))
    && Number(rasterRapidSpeed) > 0
    && Number.isFinite(Number(rasterAcceleration))
    && Number(rasterAcceleration) > 0
    && Number.isFinite(Number(rasterOverscan))
    && Number(rasterOverscan) >= 0
    && Number.isInteger(Number(rasterPassCount))
    && Number(rasterPassCount) > 0
    && Number.isFinite(Number(rasterLineOverhead))
    && Number(rasterLineOverhead) >= 0
    && Number.isFinite(Number(rasterCalibration))
    && Number(rasterCalibration) > 0
  );
  const canEstimateVectorTime = Boolean(
    filePath
    && report?.unit.is_resolved
    && mappedOperations.length > 0
    && Number.isFinite(Number(acceleration))
    && Number(acceleration) > 0
    && Number.isFinite(Number(pathStartOverhead))
    && Number(pathStartOverhead) >= 0
    && Number.isFinite(Number(calibrationFactor))
    && Number(calibrationFactor) > 0
    && mappedOperations.every((item) => (
      Number.isFinite(Number(vectorSpeeds[item.operation]))
      && Number(vectorSpeeds[item.operation]) > 0
      && Number.isInteger(Number(passCounts[item.operation]))
      && Number(passCounts[item.operation]) > 0
      && Number.isFinite(Number(pierceDelays[item.operation]))
      && Number(pierceDelays[item.operation]) >= 0
      && Number.isFinite(Number(operationCalibration[item.operation] ?? '1'))
      && Number(operationCalibration[item.operation] ?? '1') > 0
    ))
  );

  return (
    <div className="space-y-6" dir="rtl">
      <section className="space-y-2">
        <p className="text-xs font-medium text-orange-700 dark:text-orange-400">
          موتور تحلیل هندسی · DXF
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
          تحلیل فایل برش و حکاکی
        </h1>
        <p className="max-w-3xl text-sm leading-7 text-slate-600 dark:text-slate-400">
          فایل DXF آماده‌شده در نرم‌افزار طراحی را وارد کن. مختصات و چیدمان اصلی دست‌نخورده
          می‌مانند؛ این بخش فقط هندسه، لایه‌ها و طول مسیرها را تحلیل می‌کند.
        </p>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-w-0 items-center gap-3">
            <div className="rounded-lg bg-orange-600/10 p-3 text-orange-700 dark:text-orange-400">
              <FileCode2 className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h2 className="font-semibold text-slate-900 dark:text-slate-100">فایل ورودی</h2>
              <p className="mt-1 truncate text-xs text-slate-500 dark:text-slate-400" title={filePath ?? undefined}>
                {filePath ?? 'هنوز فایلی انتخاب نشده است'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={chooseFile}
            data-testid="choose-dxf-button"
            disabled={busy}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-orange-600 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <FolderOpen className="h-4 w-4" aria-hidden="true" />
            {busy ? 'در حال پردازش…' : 'انتخاب فایل DXF'}
          </button>
        </div>
      </section>

      {error && (
        <div role="alert" className="flex items-start gap-3 rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {busy && (
        <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
          <RefreshCw className="h-4 w-4 animate-spin" aria-hidden="true" />
          فایل در حال خواندن و محاسبه مسیرهاست…
        </div>
      )}

      {report && !busy && (
        <>
          <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
                  <h2 className="font-semibold text-slate-900 dark:text-slate-100">{report.file_name}</h2>
                </div>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  DXF {report.dxf_version} · {report.layers.length} لایه · {unitLabel}
                </p>
              </div>
              <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400">
                تحلیل انجام شد
              </span>
            </div>

            {!report.unit.is_resolved && (
              <div className="mt-5 rounded-lg border border-amber-300 bg-amber-50 p-4 dark:border-amber-900 dark:bg-amber-950/30">
                <div className="flex items-start gap-2 text-sm text-amber-900 dark:text-amber-200">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <p>
                    واحد فایل مشخص نیست. طول‌ها فعلاً بر اساس واحد خام نقشه هستند؛ برای تبدیل صحیح
                    به میلی‌متر، واحد واقعی فایل را تعیین کن.
                  </p>
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-3">
                  <select
                    value={unitOverrideCode}
                    onChange={(event) => setUnitOverrideCode(event.target.value)}
                    className="rounded-lg border border-amber-400 bg-white px-3 py-2 text-sm text-slate-900 dark:border-amber-800 dark:bg-slate-900 dark:text-slate-100"
                  >
                    {UNIT_OPTIONS.map((option) => (
                      <option key={option.code} value={option.code}>{option.label}</option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={busy || !filePath}
                    onClick={() => filePath && analyze(
                      filePath,
                      Number(unitOverrideCode),
                      Object.fromEntries(Object.entries(layerMapping).filter(([, value]) => value)),
                    )}
                    className="rounded-lg bg-amber-700 px-4 py-2 text-sm font-medium text-white hover:bg-amber-600 disabled:opacity-60"
                  >
                    اعمال واحد و محاسبه مجدد
                  </button>
                </div>
              </div>
            )}
          </section>

          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {[
              { label: 'موجودیت‌های اصلی', value: report.entity_count },
              { label: 'موجودیت پس از بازکردن Blockها', value: report.expanded_entity_count },
              { label: 'مسیرهای اندازه‌گیری‌شده', value: report.measured_path_count },
              {
                label: 'مجموع طول مسیر',
                value: report.total_length_mm === null
                  ? `${formatUiNumber(report.total_length_drawing_units)} واحد نقشه`
                  : `${formatUiNumber(report.total_length_mm)} mm`,
              },
            ].map((metric) => (
              <div key={metric.label} className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
                <p className="text-xs text-slate-500 dark:text-slate-400">{metric.label}</p>
                <p className="mt-2 text-xl font-semibold text-slate-900 dark:text-slate-100">
                  {typeof metric.value === 'number' ? formatUiNumber(metric.value) : metric.value}
                </p>
              </div>
            ))}
          </section>

          <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div>
              <h2 className="font-semibold text-slate-900 dark:text-slate-100">پیش‌نمایش واقعی هندسه DXF</h2>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                نمایش فقط‌خواندنی از مسیرهای دوبعدی؛ هیچ تغییری در فایل یا چیدمان ایجاد نمی‌شود.
              </p>
            </div>
            {previewError ? (
              <div role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300">پیش‌نمایش آماده نشد: {previewError}</div>
            ) : preview ? (
              <>
                <DxfGeometryPreview preview={preview} />
                <div className="flex flex-wrap gap-x-5 gap-y-2 text-xs text-slate-500 dark:text-slate-400">
                  <span>{formatUiNumber(preview.path_count)} مسیر</span>
                  <span>{formatUiNumber(preview.point_count)} نقطه</span>
                  <span>تلورانس {formatUiNumber(preview.tolerance_drawing_units)} واحد نقشه</span>
                  <span>{preview.unit.is_resolved ? preview.unit.name : 'واحد نامشخص'}</span>
                </div>
                {preview.truncated && <p className="text-xs text-amber-700 dark:text-amber-400">به دلیل محدودیت ایمنی، بخشی از هندسه نمایش داده نشده است.</p>}
                {preview.warnings.length > 0 && <ul className="list-disc space-y-1 ps-5 text-xs text-amber-700 dark:text-amber-400">{preview.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>}
              </>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">در انتظار دریافت هندسه…</p>
            )}
          </section>

          <section className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
            <div className="border-b border-slate-200 px-5 py-4 dark:border-slate-800">
              <h2 className="font-semibold text-slate-900 dark:text-slate-100">طول مسیر به تفکیک لایه</h2>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                هنوز هیچ نوع عملیات از روی نام یا رنگ لایه حدس زده نشده است.
              </p>
            </div>
            {report.by_layer.length === 0 ? (
              <p className="p-5 text-sm text-slate-500 dark:text-slate-400">
                مسیر برداری قابل اندازه‌گیری در Modelspace پیدا نشد.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-start text-sm">
                  <thead className="bg-slate-50 text-xs text-slate-500 dark:bg-slate-950/60 dark:text-slate-400">
                    <tr>
                      <th className="px-5 py-3 text-start font-medium">لایه</th>
                      <th className="px-5 py-3 text-start font-medium">تعداد مسیر</th>
                      <th className="px-5 py-3 text-start font-medium">مجموع طول</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                    {report.by_layer.map((layer) => (
                      <tr key={layer.layer}>
                        <td className="px-5 py-3 font-eng text-xs text-slate-700 dark:text-slate-300">{layer.layer}</td>
                        <td className="px-5 py-3 text-slate-700 dark:text-slate-300">{formatUiNumber(layer.path_count)}</td>
                        <td className="px-5 py-3 font-eng text-xs text-slate-700 dark:text-slate-300">
                          {layer.total_length_mm === null
                            ? `${formatUiNumber(layer.total_length_drawing_units)} drawing units`
                            : `${formatUiNumber(layer.total_length_mm)} mm`}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
            <div className="border-b border-slate-200 px-5 py-4 dark:border-slate-800">
              <h2 className="font-semibold text-slate-900 dark:text-slate-100">تعیین نوع عملیات هر لایه</h2>
              <p className="mt-1 text-xs leading-6 text-slate-500 dark:text-slate-400">
                نوع عملیات فقط با انتخاب صریح تو تعیین می‌شود؛ رنگ و نام لایه مبنای حدس‌زدن نیست.
              </p>
            </div>
            <div className="divide-y divide-slate-200 dark:divide-slate-800">
              {report.layers.map((layer) => (
                <div key={layer.name} className="flex flex-col gap-3 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <p className="font-eng text-sm font-medium text-slate-800 dark:text-slate-200">{layer.name}</p>
                    <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                      ACI {layer.color}
                      {layer.is_off ? ' · خاموش' : ''}
                      {layer.is_frozen ? ' · فریز' : ''}
                      {layer.is_locked ? ' · قفل' : ''}
                    </p>
                  </div>
                  <select
                    aria-label={`نوع عملیات لایه ${layer.name}`}
                    value={layerMapping[layer.name] ?? ''}
                    onChange={(event) => setLayerMapping((current) => ({
                      ...current,
                      [layer.name]: event.target.value,
                    }))}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 sm:w-56"
                  >
                    <option value="">بدون تخصیص</option>
                    <option value="cut">برش</option>
                    <option value="vector_engrave">حکاکی برداری</option>
                    <option value="score">خط‌اندازی / مارک</option>
                    <option value="ignore">نادیده گرفتن</option>
                  </select>
                </div>
              ))}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-5 py-4 dark:border-slate-800">
              <p className="text-xs text-slate-500 dark:text-slate-400">
                لایه‌های بدون تخصیص در محاسبات عملیات وارد نمی‌شوند.
              </p>
              <button
                type="button"
                disabled={busy || !filePath || !Object.values(layerMapping).some(Boolean)}
                onClick={() => {
                  if (!filePath) return;
                  const mapping = Object.fromEntries(
                    Object.entries(layerMapping).filter(([, operation]) => operation),
                  );
                  analyze(
                    filePath,
                    report.unit.is_resolved ? report.unit.code : undefined,
                    mapping,
                  );
                }}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
              >
                اعمال نگاشت و محاسبه عملیات
              </button>
            </div>
          </section>

          {report.operation_summary && (
            <section className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
              <div className="border-b border-slate-200 px-5 py-4 dark:border-slate-800">
                <h2 className="font-semibold text-slate-900 dark:text-slate-100">خلاصه عملیات تخصیص‌یافته</h2>
              </div>
              {report.operation_summary.by_operation.length === 0 ? (
                <p className="p-5 text-sm text-slate-500 dark:text-slate-400">
                  مسیر قابل محاسبه‌ای به عملیات برش، حکاکی یا مارک تخصیص داده نشده است.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-start text-sm">
                    <thead className="bg-slate-50 text-xs text-slate-500 dark:bg-slate-950/60 dark:text-slate-400">
                      <tr>
                        <th className="px-5 py-3 text-start font-medium">عملیات</th>
                        <th className="px-5 py-3 text-start font-medium">تعداد مسیر</th>
                        <th className="px-5 py-3 text-start font-medium">مجموع طول</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                      {report.operation_summary.by_operation.map((item) => (
                        <tr key={item.operation}>
                          <td className="px-5 py-3 text-slate-700 dark:text-slate-300">
                            {OPERATION_LABELS[item.operation] ?? item.operation}
                          </td>
                          <td className="px-5 py-3 text-slate-700 dark:text-slate-300">
                            {formatUiNumber(item.path_count)}
                          </td>
                          <td className="px-5 py-3 font-eng text-xs text-slate-700 dark:text-slate-300">
                            {item.total_length_mm === null
                              ? `${formatUiNumber(item.total_length_drawing_units)} drawing units`
                              : `${formatUiNumber(item.total_length_mm)} mm`}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {report.operation_summary.unassigned_layers.length > 0 && (
                <p className="border-t border-slate-200 px-5 py-3 text-xs text-amber-700 dark:border-slate-800 dark:text-amber-400">
                  لایه‌های بدون تخصیص: {report.operation_summary.unassigned_layers.join('، ')}
                </p>
              )}
            </section>
          )}

          {report.operation_summary && mappedOperations.length > 0 && (
            <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <div>
                <h2 className="font-semibold text-slate-900 dark:text-slate-100">برآورد اولیه زمان عملیات برداری</h2>
                <p className="mt-1 text-xs leading-6 text-slate-500 dark:text-slate-400">
                  سرعت را بر اساس تنظیم دستگاه وارد کن (mm/s). این مدل برای هر مسیر شتاب‌گیری و توقف را لحاظ می‌کند.
                </p>
              </div>

              {!report.unit.is_resolved && (
                <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-950/30 dark:text-amber-300">
                  برای تخمین زمان فیزیکی، ابتدا واحد نقشه را مشخص و به میلی‌متر تبدیل کن.
                </p>
              )}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                  پروفایل دستگاه
                  <select data-testid="machine-profile-select" value={selectedMachineProfileId} disabled={profilesLoading || machineProfiles.length === 0}
                    onChange={(event) => {
                      const selected = machineProfiles.find((item) => item.id === event.target.value);
                      setSelectedMachineProfileId(event.target.value);
                      applyMachineProfile(selected ?? { id: '', category: 'machine', name: '', payload: {}, isDefault: false });
                    }}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100">
                    <option value="">بدون پروفایل دستگاه</option>
                    {machineProfiles.map((profile) => <option key={profile.id} value={profile.id}>{profile.name}{profile.isDefault ? ' · پیش‌فرض' : ''}</option>)}
                  </select>
                </label>
                <label className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                  پروفایل ماده و ضخامت
                  <select data-testid="material-profile-select" value={selectedMaterialProfileId} disabled={profilesLoading || materialProfiles.length === 0}
                    onChange={(event) => {
                      const selected = materialProfiles.find((item) => item.id === event.target.value);
                      setSelectedMaterialProfileId(event.target.value);
                      applyMaterialProfile(selected ?? { id: '', category: 'material', name: '', payload: {}, isDefault: false });
                    }}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100">
                    <option value="">بدون پروفایل ماده</option>
                    {materialProfiles.map((profile) => <option key={profile.id} value={profile.id}>{profile.name}{profile.isDefault ? ' · پیش‌فرض' : ''}</option>)}
                  </select>
                </label>
              </div>
              {profilesError && <p role="alert" className="text-xs text-amber-700 dark:text-amber-400">بارگذاری پروفایل‌ها ناموفق بود: {profilesError}</p>}
              {!profilesLoading && machineProfiles.length === 0 && materialProfiles.length === 0 && (
                <p className="text-xs text-slate-500 dark:text-slate-400">هنوز پروفایلی ذخیره نشده است؛ مقادیر را دستی وارد کن.</p>
              )}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <label className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                  شتاب دستگاه (mm/s²)
                  <input
                    type="number"
                    min="0.01"
                    step="any"
                    data-testid="machine-acceleration"
                    value={acceleration}
                    onChange={(event) => setAcceleration(event.target.value)}
                    placeholder="مثلاً 1000"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />
                </label>
                <label className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                  سربار شروع هر مسیر (ثانیه)
                  <input
                    type="number"
                    min="0"
                    step="any"
                    data-testid="machine-path-overhead"
                    value={pathStartOverhead}
                    onChange={(event) => setPathStartOverhead(event.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />
                </label>
                <label className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                  ضریب کالیبراسیون
                  <input
                    type="number"
                    min="0.01"
                    step="any"
                    data-testid="machine-calibration"
                    value={calibrationFactor}
                    onChange={(event) => setCalibrationFactor(event.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />
                </label>
              </div>

              <div className="space-y-3">
                {mappedOperations.map((item) => (
                  <div key={item.operation} className="rounded-lg border border-slate-200 p-4 dark:border-slate-800">
                    <h3 className="mb-3 text-sm font-semibold text-slate-800 dark:text-slate-200">
                      {OPERATION_LABELS[item.operation] ?? item.operation}
                    </h3>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                      <label className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                        سرعت (mm/s)
                        <input
                          type="number"
                          min="0.01"
                          step="any"
                          data-testid={`operation-speed-${item.operation}`}
                          value={vectorSpeeds[item.operation] ?? ''}
                          onChange={(event) => setVectorSpeeds((current) => ({
                            ...current,
                            [item.operation]: event.target.value,
                          }))}
                          placeholder="مثلاً 20"
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                        />
                      </label>
                      <label className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                        تعداد پاس
                        <input
                          type="number"
                          min="1"
                          step="1"
                          data-testid={`operation-passes-${item.operation}`}
                          value={passCounts[item.operation] ?? '1'}
                          onChange={(event) => setPassCounts((current) => ({
                            ...current,
                            [item.operation]: event.target.value,
                          }))}
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                        />
                      </label>
                      <label className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                        ضریب کالیبراسیون این عملیات
                        <input
                          type="number"
                          min="0.01"
                          step="any"
                          data-testid={`operation-calibration-${item.operation}`}
                          value={operationCalibration[item.operation] ?? '1'}
                          onChange={(event) => setOperationCalibration((current) => ({
                            ...current,
                            [item.operation]: event.target.value,
                          }))}
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                        />
                      </label>
                      <label className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                        تأخیر شروع/پیرس (ثانیه)
                        <input
                          type="number"
                          min="0"
                          step="any"
                          data-testid={`operation-pierce-delay-${item.operation}`}
                          value={pierceDelays[item.operation] ?? '0'}
                          onChange={(event) => setPierceDelays((current) => ({
                            ...current,
                            [item.operation]: event.target.value,
                          }))}
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                        />
                      </label>
                    </div>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  نتیجه تقریبی است؛ جابه‌جایی سریع بین مسیرها و رفتار اختصاصی کنترلر هنوز لحاظ نشده.
                </p>
                <button
                  type="button"
                  disabled={busy || !canEstimateVectorTime}
                  onClick={() => {
                    if (!filePath || !report.unit.is_resolved) return;
                    const mapping = Object.fromEntries(
                      Object.entries(layerMapping).filter(([, operation]) => operation),
                    );
                    const operationSpeeds = Object.fromEntries(
                      mappedOperations.map((item) => [
                        item.operation,
                        Number(vectorSpeeds[item.operation]) * 60,
                      ]),
                    );
                    const operationPasses = Object.fromEntries(
                      mappedOperations.map((item) => [
                        item.operation,
                        Number(passCounts[item.operation] ?? '1'),
                      ]),
                    );
                    const operationCalibrationFactors = Object.fromEntries(
                      mappedOperations.map((item) => [
                        item.operation,
                        Number(operationCalibration[item.operation] ?? '1'),
                      ]),
                    );
                    const operationDelays = Object.fromEntries(
                      mappedOperations.map((item) => [
                        item.operation,
                        Number(pierceDelays[item.operation] ?? '0'),
                      ]),
                    );
                    analyze(filePath, report.unit.code, mapping, {
                      operation_speeds_mm_per_min: operationSpeeds,
                      acceleration_mm_per_s2: Number(acceleration),
                      pass_counts: operationPasses,
                      pierce_delay_seconds: operationDelays,
                      path_start_overhead_seconds: Number(pathStartOverhead),
                      calibration_factor: Number(calibrationFactor),
                      operation_calibration_factors: operationCalibrationFactors,
                    });
                  }}
                  className="rounded-lg bg-orange-600 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  محاسبه زمان تقریبی
                </button>
              </div>

              {report.vector_time_estimate && (
                <div className="space-y-3 rounded-lg border border-orange-200 bg-orange-50/70 p-4 dark:border-orange-900 dark:bg-orange-950/20">
                  <div className="flex flex-wrap items-end justify-between gap-3">
                    <div>
                      <p className="text-xs text-orange-800 dark:text-orange-300">زمان تخمینی کل</p>
                      <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
                        {formatUiNumber(report.vector_time_estimate.total_estimated_seconds / 60)} دقیقه
                      </p>
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-400">
                      {formatUiNumber(report.vector_time_estimate.estimated_paths)} مسیر محاسبه‌شده
                    </p>
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="rounded-md bg-white/70 p-3 dark:bg-slate-900/70">
                      <p className="text-xs text-slate-500 dark:text-slate-400">زمان حرکت</p>
                      <p className="mt-1 font-eng text-sm font-semibold text-slate-800 dark:text-slate-200">
                        {formatUiNumber(report.vector_time_estimate.total_motion_seconds)} s
                      </p>
                    </div>
                    <div className="rounded-md bg-white/70 p-3 dark:bg-slate-900/70">
                      <p className="text-xs text-slate-500 dark:text-slate-400">تأخیرها و سربار</p>
                      <p className="mt-1 font-eng text-sm font-semibold text-slate-800 dark:text-slate-200">
                        {formatUiNumber(report.vector_time_estimate.total_overhead_seconds)} s
                      </p>
                    </div>
                  </div>
                  <div className="space-y-1">
                    {report.vector_time_estimate.by_operation.map((item) => (
                      <div key={item.operation} className="flex items-center justify-between gap-3 text-xs text-slate-700 dark:text-slate-300">
                        <span>{OPERATION_LABELS[item.operation] ?? item.operation}</span>
                        <span className="font-eng">{formatUiNumber(item.total_seconds)} s</span>
                      </div>
                    ))}
                  </div>
                  <ul className="list-inside list-disc space-y-1 text-xs leading-5 text-amber-800 dark:text-amber-300">
                    {report.vector_time_estimate.warnings.map((warning, index) => (
                      <li key={index}>{warning}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          )}

          {report.warnings.length > 0 && (
            <section className="rounded-xl border border-amber-300 bg-amber-50 p-5 dark:border-amber-900 dark:bg-amber-950/30">
              <h2 className="flex items-center gap-2 font-semibold text-amber-900 dark:text-amber-200">
                <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                هشدارهای تحلیل
              </h2>
              <ul className="mt-3 list-inside list-disc space-y-2 text-sm leading-6 text-amber-900 dark:text-amber-200">
                {report.warnings.map((warning, index) => <li key={index}>{warning}</li>)}
              </ul>
            </section>
          )}
        </>
      )}
      <section className="space-y-5 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div>
          <p className="text-xs font-medium text-orange-700 dark:text-orange-400">محاسبه مستقل · Raster</p>
          <h2 className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100">
            برآورد زمان حکاکی رستری
          </h2>
          <p className="mt-1 text-xs leading-6 text-slate-500 dark:text-slate-400">
            ابعاد پیکسلی و DPI تصویر را وارد کن. این ابزار زمان اسکن را تخمین می‌زند؛ خود تصویر،
            شدت پیکسل‌ها، dithering و مدولاسیون توان را تحلیل نمی‌کند.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            { label: 'عرض تصویر (px)', value: rasterWidthPixels, set: setRasterWidthPixels },
            { label: 'ارتفاع تصویر (px)', value: rasterHeightPixels, set: setRasterHeightPixels },
            { label: 'DPI افقی', value: rasterDpiX, set: setRasterDpiX },
            { label: 'DPI عمودی', value: rasterDpiY, set: setRasterDpiY },
          ].map((field) => (
            <label key={field.label} className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
              {field.label}
              <input
                type="number"
                min="1"
                step="1"
                value={field.value}
                onChange={(event) => {
                  field.set(event.target.value);
                  setRasterEstimate(null);
                }}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              />
            </label>
          ))}
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            { label: 'سرعت اسکن (mm/s)', value: rasterScanSpeed, set: setRasterScanSpeed },
            { label: 'سرعت حرکت سریع (mm/s)', value: rasterRapidSpeed, set: setRasterRapidSpeed },
            { label: 'شتاب (mm/s²)', value: rasterAcceleration, set: setRasterAcceleration },
            { label: 'Overscan (mm)', value: rasterOverscan, set: setRasterOverscan },
            { label: 'تعداد پاس', value: rasterPassCount, set: setRasterPassCount },
            { label: 'تأخیر هر خط (s)', value: rasterLineOverhead, set: setRasterLineOverhead },
            { label: 'ضریب کالیبراسیون', value: rasterCalibration, set: setRasterCalibration },
          ].map((field) => (
            <label key={field.label} className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
              {field.label}
              <input
                type="number"
                min="0"
                step="any"
                value={field.value}
                onChange={(event) => {
                  field.set(event.target.value);
                  setRasterEstimate(null);
                }}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              />
            </label>
          ))}
          <label className="flex items-center gap-2 self-end rounded-lg border border-slate-200 px-3 py-3 text-xs text-slate-700 dark:border-slate-800 dark:text-slate-300">
            <input
              type="checkbox"
              checked={rasterBidirectional}
              onChange={(event) => {
                setRasterBidirectional(event.target.checked);
                setRasterEstimate(null);
              }}
              className="h-4 w-4 accent-orange-600"
            />
            اسکن دوطرفه
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-slate-500 dark:text-slate-400">
            سرعت‌ها را مطابق تنظیم واقعی کنترلر وارد کن؛ در ارسال به موتور به mm/min تبدیل می‌شوند.
          </p>
          <button
            type="button"
            disabled={rasterBusy || !canEstimateRasterTime}
            onClick={estimateRaster}
            className="rounded-lg bg-orange-600 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {rasterBusy ? 'در حال محاسبه…' : 'محاسبه زمان رستری'}
          </button>
        </div>

        {rasterError && (
          <p role="alert" className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
            {rasterError}
          </p>
        )}

        {rasterEstimate && (
          <div className="space-y-3 rounded-lg border border-orange-200 bg-orange-50/70 p-4 dark:border-orange-900 dark:bg-orange-950/20">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p className="text-xs text-orange-800 dark:text-orange-300">زمان تخمینی رستری</p>
                <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
                  {formatUiNumber(rasterEstimate.total_estimated_seconds)} ثانیه
                </p>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                {formatUiNumber(rasterEstimate.width_mm)} × {formatUiNumber(rasterEstimate.height_mm)} mm
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                { label: 'تعداد خطوط اسکن', value: rasterEstimate.scan_line_count },
                { label: 'فاصله خطوط', value: `${formatUiNumber(rasterEstimate.line_interval_mm)} mm` },
                { label: 'حرکت اسکن', value: `${formatUiNumber(rasterEstimate.scan_motion_seconds)} s` },
                { label: 'حرکت برگشت', value: `${formatUiNumber(rasterEstimate.return_motion_seconds)} s` },
                { label: 'حرکت بین خطوط', value: `${formatUiNumber(rasterEstimate.line_step_seconds)} s` },
                { label: 'سربار خطوط', value: `${formatUiNumber(rasterEstimate.overhead_seconds)} s` },
              ].map((metric) => (
                <div key={metric.label} className="rounded-md bg-white/70 p-3 dark:bg-slate-900/70">
                  <p className="text-xs text-slate-500 dark:text-slate-400">{metric.label}</p>
                  <p className="mt-1 text-sm font-semibold text-slate-800 dark:text-slate-200">
                    {typeof metric.value === 'number' ? formatUiNumber(metric.value) : metric.value}
                  </p>
                </div>
              ))}
            </div>
            <ul className="list-inside list-disc space-y-1 text-xs leading-5 text-amber-800 dark:text-amber-300">
              {rasterEstimate.warnings.map((warning, index) => <li key={index}>{warning}</li>)}
            </ul>
          </div>
        )}
      </section>

    </div>
  );
}
