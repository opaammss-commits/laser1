import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ADR004_THRESHOLDS,
  DEFAULT_BENCHMARK_SEED,
  OFFICIAL_ENTITY_COUNT,
  OFFICIAL_HIT_TEST_SAMPLES,
  OFFICIAL_STRESS_FRAMES,
  compareMaxThreshold,
  summarizeSamples,
  type SampleStats,
  type ThresholdComparison,
} from '../lib/benchmarkStats';
import {
  BED_HEIGHT_MM,
  BED_WIDTH_MM,
  ENTITY_ARC,
  ENTITY_CIRCLE,
  ENTITY_LINE,
  ENTITY_RECT,
  LAYER_COUNT,
  LAYER_PALETTE_DARK,
  LAYER_PALETTE_LIGHT,
  computeDatasetBufferBytes,
  generateBenchmarkDataset,
  generateHitTestQueries,
  hitTestEntity,
  type CadBenchmarkDataset,
} from '../lib/dxfBenchmark';
import { formatEngNumber, formatUiNumber, type ThemeMode } from '../lib/formatters';

interface BenchmarkCanvasViewProps {
  theme: ThemeMode;
}

interface BenchmarkRunReport {
  runTimestampUtc: string;
  environmentType: 'browser_preview_non_official';
  entityCount: number;
  seed: number;
  stressFrames: number;
  hitTestQueries: number;
  datasetGenerationMs: number | null;
  firstDrawMs: number | null;
  initialLoadToPresentedMs: number | null;
  rafIntervalStats: SampleStats | null;
  drawExecStats: SampleStats | null;
  hitTestBatchStats: SampleStats | null;
  hitTestHitRatePct: number | null;
  longTaskSupported: boolean;
  longTasksOver200Ms: number | null;
  longTasksOver50Ms: number | null;
  geometryBufferBytes: number;
  rendererRssMb: null; // Always null in browser preview; must be recorded on Windows
}

interface HardwareMetadata {
  cpu: string;
  ram: string;
  gpu: string;
  windowsVersion: string;
  webView2Version: string;
  resolutionAndDpi: string;
}

const INITIAL_REPORT: BenchmarkRunReport = {
  runTimestampUtc: '',
  environmentType: 'browser_preview_non_official',
  entityCount: OFFICIAL_ENTITY_COUNT,
  seed: DEFAULT_BENCHMARK_SEED,
  stressFrames: OFFICIAL_STRESS_FRAMES,
  hitTestQueries: OFFICIAL_HIT_TEST_SAMPLES,
  datasetGenerationMs: null,
  firstDrawMs: null,
  initialLoadToPresentedMs: null,
  rafIntervalStats: null,
  drawExecStats: null,
  hitTestBatchStats: null,
  hitTestHitRatePct: null,
  longTaskSupported: false,
  longTasksOver200Ms: null,
  longTasksOver50Ms: null,
  geometryBufferBytes: 0,
  rendererRssMb: null,
};

function comparisonLabel(cmp: ThresholdComparison): string {
  if (cmp === 'within_limit') return 'زیر آستانه (پیش‌نمایش)';
  if (cmp === 'exceeds_limit') return 'بالاتر از آستانه';
  return 'اندازه‌گیری‌نشده';
}

function comparisonClass(cmp: ThresholdComparison): string {
  if (cmp === 'within_limit') return 'text-emerald-700 dark:text-emerald-400';
  if (cmp === 'exceeds_limit') return 'text-red-700 dark:text-red-400';
  return 'text-slate-500 dark:text-slate-400';
}

function isLongTaskSupported(): boolean {
  if (typeof PerformanceObserver === 'undefined') return false;
  const supported = PerformanceObserver.supportedEntryTypes;
  return Array.isArray(supported) && supported.includes('longtask');
}

function detectInitialResolution(): string {
  if (typeof window === 'undefined') return '';
  const w = window.screen?.width ?? 0;
  const h = window.screen?.height ?? 0;
  const dpr = window.devicePixelRatio || 1;
  return `${w}×${h} @ ${Math.round(dpr * 100)}% DPI`;
}

export function BenchmarkCanvasView({ theme }: BenchmarkCanvasViewProps) {
  const [entityCount, setEntityCount] = useState<number>(OFFICIAL_ENTITY_COUNT);
  const [visibleLayers, setVisibleLayers] = useState<boolean[]>(() =>
    Array.from({ length: LAYER_COUNT }, () => true),
  );
  const [isRunning, setIsRunning] = useState(false);
  const [report, setReport] = useState<BenchmarkRunReport>(() => ({
    ...INITIAL_REPORT,
    longTaskSupported: isLongTaskSupported(),
  }));
  const [liveHoverStats, setLiveHoverStats] = useState<SampleStats>(() => summarizeSamples([]));
  const [hoveredEntityId, setHoveredEntityId] = useState<number>(-1);
  const [cursorWorldMm, setCursorWorldMm] = useState<{ x: number; y: number } | null>(null);
  const [hardware, setHardware] = useState<HardwareMetadata>(() => ({
    cpu: '',
    ram: '',
    gpu: '',
    windowsVersion: '',
    webView2Version: '',
    resolutionAndDpi: detectInitialResolution(),
  }));

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const datasetRef = useRef<CadBenchmarkDataset | null>(null);
  const cameraRef = useRef({ scale: 1, offsetX: 30, offsetY: 30 });
  const dragRef = useRef({ active: false, lastX: 0, lastY: 0 });
  const liveHoverSamplesRef = useRef<number[]>([]);
  const rafCancelRef = useRef<number | null>(null);
  const activeRunIdRef = useRef(0);
  const rafPendingRef = useRef(false);

  const resizeCanvasAndFit = useCallback(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;
    const rect = container.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    canvas.style.width = `${rect.width}px`;
    canvas.style.height = `${rect.height}px`;

    const pad = 28;
    const scaleX = (rect.width - pad * 2) / BED_WIDTH_MM;
    const scaleY = (rect.height - pad * 2) / BED_HEIGHT_MM;
    const scale = Math.max(0.1, Math.min(scaleX, scaleY));
    cameraRef.current = {
      scale,
      offsetX: (rect.width - BED_WIDTH_MM * scale) / 2,
      offsetY: (rect.height - BED_HEIGHT_MM * scale) / 2,
    };
  }, []);

  const drawScene = useCallback(
    (highlightIdx = -1): number => {
      const canvas = canvasRef.current;
      const ds = datasetRef.current;
      if (!canvas || !ds) return 0;
      const ctx = canvas.getContext('2d');
      if (!ctx) return 0;

      const t0 = performance.now();
      const dpr = window.devicePixelRatio || 1;
      const width = canvas.width / dpr;
      const height = canvas.height / dpr;
      const { scale, offsetX, offsetY } = cameraRef.current;
      const palette = theme === 'dark' ? LAYER_PALETTE_DARK : LAYER_PALETTE_LIGHT;

      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.fillStyle = theme === 'dark' ? '#020617' : '#f8fafc';
      ctx.fillRect(0, 0, width, height);

      ctx.translate(offsetX, offsetY);
      ctx.scale(scale, scale);

      ctx.strokeStyle = theme === 'dark' ? '#475569' : '#94a3b8';
      ctx.lineWidth = Math.max(0.5, 1.2 / scale);
      ctx.strokeRect(0, 0, BED_WIDTH_MM, BED_HEIGHT_MM);

      ctx.lineWidth = Math.max(0.25, 0.9 / scale);
      for (let l = 0; l < LAYER_COUNT; l += 1) {
        if (!visibleLayers[l]) continue;
        ctx.beginPath();
        ctx.strokeStyle = palette[l];
        for (let i = 0; i < ds.count; i += 1) {
          if (ds.layer[i] !== l) continue;
          const k = ds.kind[i];
          if (k === ENTITY_LINE) {
            ctx.moveTo(ds.x1[i], ds.y1[i]);
            ctx.lineTo(ds.x2[i], ds.y2[i]);
          } else if (k === ENTITY_RECT) {
            ctx.rect(ds.x1[i], ds.y1[i], ds.x2[i], ds.y2[i]);
          } else if (k === ENTITY_CIRCLE) {
            const cx = ds.x1[i];
            const cy = ds.y1[i];
            const r = ds.x2[i];
            ctx.moveTo(cx + r, cy);
            ctx.arc(cx, cy, r, 0, Math.PI * 2);
          } else if (k === ENTITY_ARC) {
            const cx = ds.x1[i];
            const cy = ds.y1[i];
            const r = ds.x2[i];
            const start = ds.y2[i];
            ctx.moveTo(cx + Math.cos(start) * r, cy + Math.sin(start) * r);
            ctx.arc(cx, cy, r, start, start + Math.PI * 0.85);
          }
        }
        ctx.stroke();
      }

      if (highlightIdx >= 0 && highlightIdx < ds.count && visibleLayers[ds.layer[highlightIdx]]) {
        const k = ds.kind[highlightIdx];
        ctx.beginPath();
        ctx.strokeStyle = theme === 'dark' ? '#ffffff' : '#0f172a';
        ctx.lineWidth = Math.max(1, 2.5 / scale);
        if (k === ENTITY_LINE) {
          ctx.moveTo(ds.x1[highlightIdx], ds.y1[highlightIdx]);
          ctx.lineTo(ds.x2[highlightIdx], ds.y2[highlightIdx]);
        } else if (k === ENTITY_RECT) {
          ctx.rect(ds.x1[highlightIdx], ds.y1[highlightIdx], ds.x2[highlightIdx], ds.y2[highlightIdx]);
        } else if (k === ENTITY_CIRCLE) {
          ctx.arc(ds.x1[highlightIdx], ds.y1[highlightIdx], ds.x2[highlightIdx], 0, Math.PI * 2);
        } else {
          const s = ds.y2[highlightIdx];
          ctx.arc(ds.x1[highlightIdx], ds.y1[highlightIdx], ds.x2[highlightIdx], s, s + Math.PI * 0.85);
        }
        ctx.stroke();
      }

      ctx.restore();
      return performance.now() - t0;
    },
    [theme, visibleLayers],
  );

  const measureInitialLoad = useCallback(
    (count: number) => {
      const runId = ++activeRunIdRef.current;
      const tInitStart = performance.now();

      const tGenStart = performance.now();
      const ds = generateBenchmarkDataset(count, DEFAULT_BENCHMARK_SEED);
      const generationMs = performance.now() - tGenStart;
      const bufferBytes = computeDatasetBufferBytes(ds);

      datasetRef.current = ds;
      liveHoverSamplesRef.current = [];
      setLiveHoverStats(summarizeSamples([]));
      setHoveredEntityId(-1);

      resizeCanvasAndFit();
      const firstDrawMs = drawScene(-1);

      // Double rAF approximates the moment the first complete frame is actually presented
      requestAnimationFrame(() => {
        if (activeRunIdRef.current !== runId) return;
        requestAnimationFrame(() => {
          if (activeRunIdRef.current !== runId) return;
          const totalToPresentedMs = performance.now() - tInitStart;
          setReport((prev) => ({
            ...prev,
            runTimestampUtc: new Date().toISOString(),
            entityCount: count,
            datasetGenerationMs: generationMs,
            firstDrawMs,
            initialLoadToPresentedMs: totalToPresentedMs,
            geometryBufferBytes: bufferBytes,
            rafIntervalStats: null,
            drawExecStats: null,
            hitTestBatchStats: null,
            hitTestHitRatePct: null,
            longTasksOver200Ms: null,
            longTasksOver50Ms: null,
          }));
        });
      });
    },
    [drawScene, resizeCanvasAndFit],
  );

  useEffect(() => {
    measureInitialLoad(entityCount);
    const onResize = () => {
      resizeCanvasAndFit();
      drawScene(-1);
    };
    window.addEventListener('resize', onResize);
    return () => {
      window.removeEventListener('resize', onResize);
      if (rafCancelRef.current !== null) {
        cancelAnimationFrame(rafCancelRef.current);
      }
    };
  }, [entityCount, measureInitialLoad, resizeCanvasAndFit, drawScene]);

  useEffect(() => {
    drawScene(hoveredEntityId);
  }, [theme, visibleLayers, drawScene, hoveredEntityId]);

  const scheduleDraw = useCallback(
    (highlightIdx = -1) => {
      if (rafPendingRef.current) return;
      rafPendingRef.current = true;
      requestAnimationFrame(() => {
        rafPendingRef.current = false;
        drawScene(highlightIdx);
      });
    },
    [drawScene],
  );

  const runFullBenchmark = useCallback(() => {
    if (isRunning) return;
    if (rafCancelRef.current !== null) {
      cancelAnimationFrame(rafCancelRef.current);
      rafCancelRef.current = null;
    }

    const runId = ++activeRunIdRef.current;
    setIsRunning(true);
    liveHoverSamplesRef.current = [];
    setLiveHoverStats(summarizeSamples([]));
    setHoveredEntityId(-1);

    const longSupported = isLongTaskSupported();
    let longOver200 = 0;
    let longOver50 = 0;
    let observer: PerformanceObserver | null = null;

    if (longSupported) {
      try {
        observer = new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            if (entry.duration > 200) longOver200 += 1;
            if (entry.duration > 50) longOver50 += 1;
          }
        });
        observer.observe({ entryTypes: ['longtask'] });
      } catch {
        observer = null;
      }
    }

    const flushLongTasks = () => {
      if (!observer) return;
      try {
        for (const entry of observer.takeRecords()) {
          if (entry.duration > 200) longOver200 += 1;
          if (entry.duration > 50) longOver50 += 1;
        }
      } catch {
        // ignore unsupported takeRecords
      }
      observer.disconnect();
      observer = null;
    };

    // Step 1: Measure full initial load (generation -> canvas setup -> first draw -> presented)
    const tInitStart = performance.now();
    const tGenStart = performance.now();
    const ds = generateBenchmarkDataset(entityCount, DEFAULT_BENCHMARK_SEED);
    const generationMs = performance.now() - tGenStart;
    const bufferBytes = computeDatasetBufferBytes(ds);

    datasetRef.current = ds;
    resizeCanvasAndFit();
    const firstDrawMs = drawScene(-1);

    // Step 2: Run 500 deterministic hit-test queries
    const queries = generateHitTestQueries(OFFICIAL_HIT_TEST_SAMPLES, 9001);
    const hitSamples: number[] = [];
    let hitsFound = 0;
    for (let i = 0; i < queries.length; i += 1) {
      const q = queries[i];
      const th0 = performance.now();
      const hit = hitTestEntity(ds, q.worldX, q.worldY, q.toleranceMm, visibleLayers);
      hitSamples.push(performance.now() - th0);
      if (hit >= 0) hitsFound += 1;
    }
    const hitStats = summarizeSamples(hitSamples);
    const hitRatePct = (hitsFound / queries.length) * 100;

    // Wait for first frame presentation, then run 120 consecutive pan/zoom rAF frames
    rafCancelRef.current = requestAnimationFrame(() => {
      if (activeRunIdRef.current !== runId) {
        flushLongTasks();
        return;
      }
      rafCancelRef.current = requestAnimationFrame(() => {
        if (activeRunIdRef.current !== runId) {
          flushLongTasks();
          return;
        }
        const initialLoadToPresentedMs = performance.now() - tInitStart;
        const rafIntervals: number[] = [];
        const drawExecTimes: number[] = [];
        let prevRafTs: number | null = null;
        let frameIndex = 0;

        const tick = (rafTs: number) => {
          if (activeRunIdRef.current !== runId) {
            flushLongTasks();
            return;
          }
          if (prevRafTs !== null) {
            rafIntervals.push(rafTs - prevRafTs);
          }
          prevRafTs = rafTs;

          const phase = frameIndex / OFFICIAL_STRESS_FRAMES;
          const zoomFactor = frameIndex < OFFICIAL_STRESS_FRAMES / 2 ? 1.012 : 1 / 1.012;
          cameraRef.current.scale = Math.max(0.3, Math.min(12, cameraRef.current.scale * zoomFactor));
          cameraRef.current.offsetX += Math.sin(phase * Math.PI * 6) * 5;
          cameraRef.current.offsetY += Math.cos(phase * Math.PI * 4) * 3.5;

          const drawMs = drawScene(-1);
          drawExecTimes.push(drawMs);

          frameIndex += 1;
          if (frameIndex <= OFFICIAL_STRESS_FRAMES) {
            rafCancelRef.current = requestAnimationFrame(tick);
          } else {
            rafCancelRef.current = null;
            flushLongTasks();
            setReport({
              runTimestampUtc: new Date().toISOString(),
              environmentType: 'browser_preview_non_official',
              entityCount,
              seed: DEFAULT_BENCHMARK_SEED,
              stressFrames: OFFICIAL_STRESS_FRAMES,
              hitTestQueries: OFFICIAL_HIT_TEST_SAMPLES,
              datasetGenerationMs: generationMs,
              firstDrawMs,
              initialLoadToPresentedMs,
              rafIntervalStats: summarizeSamples(rafIntervals),
              drawExecStats: summarizeSamples(drawExecTimes),
              hitTestBatchStats: hitStats,
              hitTestHitRatePct: hitRatePct,
              longTaskSupported: longSupported,
              longTasksOver200Ms: longSupported ? longOver200 : null,
              longTasksOver50Ms: longSupported ? longOver50 : null,
              geometryBufferBytes: bufferBytes,
              rendererRssMb: null,
            });
            setIsRunning(false);
          }
        };

        rafCancelRef.current = requestAnimationFrame(tick);
      });
    });
  }, [drawScene, entityCount, isRunning, resizeCanvasAndFit, visibleLayers]);

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    dragRef.current = { active: true, lastX: e.clientX, lastY: e.clientY };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    const ds = datasetRef.current;
    if (!canvas || !ds) return;
    const rect = canvas.getBoundingClientRect();
    const sx = e.clientX - rect.left;
    const sy = e.clientY - rect.top;

    if (dragRef.current.active) {
      cameraRef.current.offsetX += e.clientX - dragRef.current.lastX;
      cameraRef.current.offsetY += e.clientY - dragRef.current.lastY;
      dragRef.current.lastX = e.clientX;
      dragRef.current.lastY = e.clientY;
      scheduleDraw(-1);
      return;
    }

    const wx = (sx - cameraRef.current.offsetX) / cameraRef.current.scale;
    const wy = (sy - cameraRef.current.offsetY) / cameraRef.current.scale;
    const t0 = performance.now();
    const hit = hitTestEntity(ds, wx, wy, Math.max(4, 10 / cameraRef.current.scale), visibleLayers);
    const dt = performance.now() - t0;

    liveHoverSamplesRef.current.push(dt);
    if (liveHoverSamplesRef.current.length > 200) {
      liveHoverSamplesRef.current.shift();
    }
    setLiveHoverStats(summarizeSamples(liveHoverSamplesRef.current));
    setHoveredEntityId(hit);
    setCursorWorldMm({ x: wx, y: wy });
    scheduleDraw(hit);
  };

  const handlePointerUp = () => {
    dragRef.current.active = false;
  };

  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const sx = e.clientX - rect.left;
    const sy = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.15 : 0.87;
    const prevScale = cameraRef.current.scale;
    const nextScale = Math.max(0.25, Math.min(25, prevScale * factor));
    const ratio = nextScale / prevScale;
    cameraRef.current.offsetX = sx - (sx - cameraRef.current.offsetX) * ratio;
    cameraRef.current.offsetY = sy - (sy - cameraRef.current.offsetY) * ratio;
    cameraRef.current.scale = nextScale;
    scheduleDraw(-1);
  };

  const toggleLayer = (idx: number) => {
    setVisibleLayers((prev) => prev.map((v, i) => (i === idx ? !v : v)));
  };

  const exportJsonReport = () => {
    const payload = {
      schema: 'lasercalc.adr004.benchmark.v2',
      officialAcceptancePass: false,
      note: 'Do not mark ADR-004 PASS until measured on minimum-baseline Windows WebView2 hardware including Task Manager RSS.',
      hardware,
      browserMeta: {
        userAgent: typeof navigator !== 'undefined' ? navigator.userAgent : '',
        hardwareConcurrency: typeof navigator !== 'undefined' ? navigator.hardwareConcurrency : null,
        devicePixelRatio: typeof window !== 'undefined' ? window.devicePixelRatio : 1,
      },
      report,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `lasercalc-adr004-${entityCount}-${DEFAULT_BENCHMARK_SEED}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const initCmp = compareMaxThreshold(report.initialLoadToPresentedMs, ADR004_THRESHOLDS.initialLoadMs);
  const rafCmp = compareMaxThreshold(
    report.rafIntervalStats ? report.rafIntervalStats.p95 : null,
    ADR004_THRESHOLDS.p95FrameIntervalMs,
  );
  const hitCmp = compareMaxThreshold(
    report.hitTestBatchStats ? report.hitTestBatchStats.p95 : null,
    ADR004_THRESHOLDS.hitTestP95Ms,
  );
  const longCmp = compareMaxThreshold(report.longTasksOver200Ms, ADR004_THRESHOLDS.longTasksOver200Ms);
  const impliedFps =
    report.rafIntervalStats && report.rafIntervalStats.p95 > 0
      ? 1000 / report.rafIntervalStats.p95
      : null;

  const palette = theme === 'dark' ? LAYER_PALETTE_DARK : LAYER_PALETTE_LIGHT;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 border-b border-slate-200 pb-5 dark:border-slate-800 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            ADR-004 · میز <span className="font-eng">900 × 600 mm</span> · seed{' '}
            <span className="font-eng">{DEFAULT_BENCHMARK_SEED}</span> · ۶ لایه قابل تنظیم ·
            پیش‌نمایش مرورگر (غیررسمی)
          </p>
          <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
            آزمون کارایی رندر ۲۰٬۰۰۰ المان برداری
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            این اجرا صرفاً سنجش پیش‌نمایش مرورگر است. تا زمانی که تمام معیارها شامل حافظه RSS روی
            سخت‌افزار مرجع ویندوز و WebView2 اندازه‌گیری نشوند، معیار ADR-004 تأیید نهایی نمی‌شود.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-900">
            {[5000, 10000, OFFICIAL_ENTITY_COUNT].map((val) => (
              <button
                key={val}
                type="button"
                disabled={isRunning}
                onClick={() => setEntityCount(val)}
                className={`whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-50 ${
                  entityCount === val
                    ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100'
                }`}
              >
                <span className="num-fa">{formatUiNumber(val)}</span> المان
              </button>
            ))}
          </div>

          <button
            type="button"
            disabled={isRunning}
            onClick={() => {
              resizeCanvasAndFit();
              drawScene(-1);
            }}
            className="whitespace-nowrap rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            نمای کامل میز
          </button>

          <button
            type="button"
            onClick={runFullBenchmark}
            disabled={isRunning}
            className="whitespace-nowrap rounded-lg bg-orange-600 px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-orange-500 disabled:opacity-60"
          >
            {isRunning ? 'در حال اجرای ۱۲۰ فریم...' : 'اجرای آزمون کامل ۱۲۰ فریم'}
          </button>

          <button
            type="button"
            onClick={exportJsonReport}
            disabled={isRunning || report.initialLoadToPresentedMs === null}
            className="whitespace-nowrap rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            خروجی JSON
          </button>
        </div>
      </div>

      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">بارگذاری تا نمایش اولین فریم</p>
          <p className="font-eng mt-1.5 text-xl font-semibold text-slate-900 dark:text-slate-100">
            {report.initialLoadToPresentedMs !== null
              ? `${formatEngNumber(report.initialLoadToPresentedMs, 1)} ms`
              : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            تولید:{' '}
            <span className="font-eng">
              {report.datasetGenerationMs !== null ? `${formatEngNumber(report.datasetGenerationMs, 1)} ms` : '—'}
            </span>{' '}
            · رسم:{' '}
            <span className="font-eng">
              {report.firstDrawMs !== null ? `${formatEngNumber(report.firstDrawMs, 1)} ms` : '—'}
            </span>
          </p>
          <p className={`mt-1 text-xs font-medium ${comparisonClass(initCmp)}`}>
            {comparisonLabel(initCmp)} · <span className="font-eng">&le; 500 ms</span>
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">فاصله فریم rAF (p95)</p>
          <p className="font-eng mt-1.5 text-xl font-semibold text-slate-900 dark:text-slate-100">
            {report.rafIntervalStats ? `${formatEngNumber(report.rafIntervalStats.p95, 1)} ms` : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            رسم CPU (p95):{' '}
            <span className="font-eng">
              {report.drawExecStats ? `${formatEngNumber(report.drawExecStats.p95, 1)} ms` : '—'}
            </span>
            {impliedFps !== null ? (
              <>
                {' '}
                · <span className="font-eng">{formatEngNumber(impliedFps, 0)} FPS</span>
              </>
            ) : null}
          </p>
          <p className={`mt-1 text-xs font-medium ${comparisonClass(rafCmp)}`}>
            {comparisonLabel(rafCmp)} · <span className="font-eng">&le; 33.3 ms</span>
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">آزمون ۵۰۰ جست‌وجوی مکانی (p95)</p>
          <p className="font-eng mt-1.5 text-xl font-semibold text-slate-900 dark:text-slate-100">
            {report.hitTestBatchStats ? `${formatEngNumber(report.hitTestBatchStats.p95, 3)} ms` : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            میانگین:{' '}
            <span className="font-eng">
              {report.hitTestBatchStats ? `${formatEngNumber(report.hitTestBatchStats.mean, 3)} ms` : '—'}
            </span>{' '}
            · بیشینه:{' '}
            <span className="font-eng">
              {report.hitTestBatchStats ? `${formatEngNumber(report.hitTestBatchStats.max, 3)} ms` : '—'}
            </span>
          </p>
          <p className={`mt-1 text-xs font-medium ${comparisonClass(hitCmp)}`}>
            {comparisonLabel(hitCmp)} · <span className="font-eng">&le; 16 ms</span>
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">وقفه‌های بلند (&gt; ۲۰۰ میلی‌ثانیه)</p>
          <p className="font-eng mt-1.5 text-xl font-semibold text-slate-900 dark:text-slate-100">
            {!report.longTaskSupported
              ? 'N/A'
              : report.longTasksOver200Ms !== null
                ? report.longTasksOver200Ms
                : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {!report.longTaskSupported
              ? 'پشتیبانی‌نشده در این مرورگر'
              : report.longTasksOver50Ms !== null
                ? `>50ms: ${report.longTasksOver50Ms}`
                : 'ایزوله‌شده در بازه آزمون'}
          </p>
          <p className={`mt-1 text-xs font-medium ${comparisonClass(longCmp)}`}>
            {!report.longTaskSupported ? 'در انتظار WebView2' : comparisonLabel(longCmp)} ·{' '}
            <span className="font-eng">0</span>
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">حافظه RSS رندرر</p>
          <p className="mt-1.5 text-xl font-semibold text-slate-900 dark:text-slate-100">نامشخص</p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            بافر هندسه JS:{' '}
            <span className="font-eng">
              {formatEngNumber(report.geometryBufferBytes / 1024, 1)} KiB
            </span>{' '}
            (نه RSS)
          </p>
          <p className="mt-1 text-xs font-medium text-amber-700 dark:text-amber-400">
            نیازمند Windows · <span className="font-eng">&le; 250 MB</span>
          </p>
        </div>
      </section>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-2.5 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
          <div className="flex flex-wrap items-center gap-3">
            <span>
              مختصات:{' '}
              <span className="font-eng text-slate-900 dark:text-slate-100">
                {cursorWorldMm
                  ? `${formatEngNumber(cursorWorldMm.x, 1)}, ${formatEngNumber(cursorWorldMm.y, 1)} mm`
                  : '—'}
              </span>
            </span>
            <span>
              المان:{' '}
              <span className="font-eng text-slate-900 dark:text-slate-100">
                {hoveredEntityId >= 0 ? `#${hoveredEntityId}` : 'هیچ'}
              </span>
            </span>
            <span>
              هاور زنده ({liveHoverStats.count}):{' '}
              <span className="font-eng text-slate-900 dark:text-slate-100">
                p95 {formatEngNumber(liveHoverStats.p95, 3)} ms
              </span>
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="text-slate-500 dark:text-slate-400">لایه‌ها:</span>
            {Array.from({ length: LAYER_COUNT }, (_, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => toggleLayer(idx)}
                className={`rounded border px-2 py-0.5 text-xs transition-opacity ${
                  visibleLayers[idx]
                    ? 'border-slate-300 text-slate-800 dark:border-slate-700 dark:text-slate-200'
                    : 'border-slate-200 text-slate-400 opacity-50 dark:border-slate-800'
                }`}
              >
                <span className="font-eng" style={{ color: palette[idx] }}>
                  L{idx + 1}
                </span>
              </button>
            ))}
          </div>
        </div>
        <div ref={containerRef} className="relative h-[440px] w-full select-none">
          <canvas
            ref={canvasRef}
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            onPointerLeave={handlePointerUp}
            onWheel={handleWheel}
            className="block h-full w-full cursor-grab active:cursor-grabbing"
          />
        </div>
      </div>

      <section className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            ثبت مشخصات سخت‌افزار و محیط آزمون رسمی
          </h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            پیش از ذخیره خروجی JSON روی سخت‌افزار مرجع ویندوز، فیلدهای زیر را تکمیل کنید.
          </p>
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {(
              [
                ['cpu', 'پردازنده (CPU)', 'e.g. Intel Core i5-8250U'],
                ['ram', 'حافظه (RAM)', 'e.g. 8 GB DDR4'],
                ['gpu', 'گرافیک (GPU)', 'e.g. Intel UHD 620'],
                ['windowsVersion', 'نسخه Windows', 'e.g. Windows 10 22H2 (19045)'],
                ['webView2Version', 'نسخه WebView2', 'e.g. 131.0.2903.xx'],
                ['resolutionAndDpi', 'وضوح تصویر و DPI', '1920×1080 @ 100% DPI'],
              ] as const
            ).map(([key, label, placeholder]) => (
              <div key={key} className="space-y-1">
                <label className="block text-xs text-slate-600 dark:text-slate-400">{label}</label>
                <input
                  type="text"
                  value={hardware[key]}
                  placeholder={placeholder}
                  onChange={(e) => setHardware((prev) => ({ ...prev, [key]: e.target.value }))}
                  className="font-eng w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs text-slate-900 focus:border-orange-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                />
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            روش تکرارپذیر اندازه‌گیری حافظه RSS در Windows
          </h2>
          <ol className="mt-3 list-decimal space-y-2 ps-5 text-xs leading-6 text-slate-600 dark:text-slate-400">
            <li>
              برنامه LaserCalc را با فیکسچر <span className="font-eng">20,000</span> المان باز کنید
              و یک بار آزمون کامل <span className="font-eng">120</span> فریم را اجرا نمایید.
            </li>
            <li>
              در Windows Task Manager به تب <span className="font-eng">Details</span> بروید و مقدار{' '}
              <span className="font-eng">Memory (active private working set)</span> مربوط به پردازه{' '}
              <span className="font-eng">msedgewebview2.exe</span> (رندرر LaserCalc) را ثبت کنید.
            </li>
            <li>
              برای تأیید دقیق‌تر، از WebView2 DevTools تب <span className="font-eng">Memory</span>{' '}
              یک <span className="font-eng">Heap snapshot</span> بگیرید و کنار خروجی JSON این صفحه
              نگهداری نمایید.
            </li>
          </ol>
          <p className="mt-3 border-t border-slate-200 pt-3 text-xs text-amber-700 dark:border-slate-800 dark:text-amber-400">
            وضعیت رسمی ADR-004: معلق — تا پیش از اندازه‌گیری روی سخت‌افزار حداقل Windows
            علامت‌گذاری PASS انجام نمی‌شود.
          </p>
        </div>
      </section>
    </div>
  );
}
