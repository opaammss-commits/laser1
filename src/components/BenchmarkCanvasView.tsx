import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ADR004_THRESHOLDS,
  DEFAULT_BENCHMARK_SEED,
  OFFICIAL_ENTITY_COUNT,
  OFFICIAL_HIT_TEST_SAMPLES,
  OFFICIAL_STRESS_FRAMES,
  areAllLayersVisible,
  buildOfficialLayerMask,
  compareMaxThreshold,
  runPhasedBenchmarkSequence,
  startScopedLongTaskTracker,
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
  environmentType: 'tauri_webview2' | 'browser_preview_non_official';
  benchmarkScope: 'synthetic_canvas_rendering_only_not_dxf_import';
  entityCount: number;
  seed: number;
  stressFrames: number;
  hitTestQueries: number;
  layersVisibleDuringRun: boolean[];
  allSixLayersEnabled: boolean;
  layersWereTemporarilyForced: boolean;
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
  environmentType: detectRuntimeEnvironment(),
  benchmarkScope: 'synthetic_canvas_rendering_only_not_dxf_import',
  entityCount: OFFICIAL_ENTITY_COUNT,
  seed: DEFAULT_BENCHMARK_SEED,
  stressFrames: OFFICIAL_STRESS_FRAMES,
  hitTestQueries: OFFICIAL_HIT_TEST_SAMPLES,
  layersVisibleDuringRun: buildOfficialLayerMask(LAYER_COUNT),
  allSixLayersEnabled: true,
  layersWereTemporarilyForced: false,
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

function detectRuntimeEnvironment(): BenchmarkRunReport['environmentType'] {
  if (typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window) {
    return 'tauri_webview2';
  }
  return 'browser_preview_non_official';
}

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

function detectInitialResolution(): string {
  if (typeof window === 'undefined') return '';
  const w = window.screen?.width ?? 0;
  const h = window.screen?.height ?? 0;
  const dpr = window.devicePixelRatio || 1;
  return `${w}×${h} @ ${Math.round(dpr * 100)}% DPI`;
}

function createBrowserLongTaskTracker() {
  const supportedTypes =
    typeof PerformanceObserver !== 'undefined' ? PerformanceObserver.supportedEntryTypes : undefined;
  return startScopedLongTaskTracker(supportedTypes, (onEntries) => {
    const obs = new PerformanceObserver((list) => {
      onEntries(list.getEntries().map((e) => ({ duration: e.duration })));
    });
    return obs;
  });
}

export function BenchmarkCanvasView({ theme }: BenchmarkCanvasViewProps) {
  const [entityCount, setEntityCount] = useState<number>(OFFICIAL_ENTITY_COUNT);
  const [visibleLayers, setVisibleLayers] = useState<boolean[]>(() =>
    buildOfficialLayerMask(LAYER_COUNT),
  );
  const [isRunning, setIsRunning] = useState(false);
  const [report, setReport] = useState<BenchmarkRunReport>(INITIAL_REPORT);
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
  const restoreMaskRef = useRef<boolean[] | null>(null);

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
    (highlightIdx = -1, layerMaskOverride?: readonly boolean[]): number => {
      const canvas = canvasRef.current;
      const ds = datasetRef.current;
      if (!canvas || !ds) return 0;
      const ctx = canvas.getContext('2d');
      if (!ctx) return 0;

      const activeMask = layerMaskOverride ?? visibleLayers;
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
        if (!activeMask[l]) continue;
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

      if (highlightIdx >= 0 && highlightIdx < ds.count && activeMask[ds.layer[highlightIdx]]) {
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

  // Measure Phase A identically on initial mount / entityCount change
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
      const firstDrawMs = drawScene(-1, visibleLayers);

      requestAnimationFrame(() => {
        if (activeRunIdRef.current !== runId) return;
        requestAnimationFrame(() => {
          if (activeRunIdRef.current !== runId) return;
          const totalToPresentedMs = performance.now() - tInitStart;
          const allEnabled = areAllLayersVisible(visibleLayers, LAYER_COUNT);
          setReport((prev) => ({
            ...prev,
            runTimestampUtc: new Date().toISOString(),
            entityCount: count,
            layersVisibleDuringRun: [...visibleLayers],
            allSixLayersEnabled: allEnabled,
            layersWereTemporarilyForced: false,
            datasetGenerationMs: generationMs,
            firstDrawMs,
            initialLoadToPresentedMs: totalToPresentedMs,
            geometryBufferBytes: bufferBytes,
            rafIntervalStats: null,
            drawExecStats: null,
            hitTestBatchStats: null,
            hitTestHitRatePct: null,
            longTaskSupported: false,
            longTasksOver200Ms: null,
            longTasksOver50Ms: null,
          }));
        });
      });
    },
    [drawScene, resizeCanvasAndFit, visibleLayers],
  );

  useEffect(() => {
    measureInitialLoad(entityCount);
    const onResize = () => {
      resizeCanvasAndFit();
      drawScene(-1);
    };
    window.addEventListener('resize', onResize);
    return () => {
      activeRunIdRef.current += 1;
      window.removeEventListener('resize', onResize);
      if (rafCancelRef.current !== null) {
        cancelAnimationFrame(rafCancelRef.current);
      }
      if (restoreMaskRef.current) {
        restoreMaskRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entityCount]);

  useEffect(() => {
    if (!isRunning) {
      drawScene(hoveredEntityId);
    }
  }, [theme, visibleLayers, drawScene, hoveredEntityId, isRunning]);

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
    const previousMask = [...visibleLayers];
    const officialMask = buildOfficialLayerMask(LAYER_COUNT);
    const forcedAllVisible = !areAllLayersVisible(previousMask, LAYER_COUNT);

    if (forcedAllVisible) {
      restoreMaskRef.current = previousMask;
      setVisibleLayers(officialMask);
    } else {
      restoreMaskRef.current = null;
    }

    setIsRunning(true);
    liveHoverSamplesRef.current = [];
    setLiveHoverStats(summarizeSamples([]));
    setHoveredEntityId(-1);

    // Strictly isolated 3-phase execution via shared tested helper
    runPhasedBenchmarkSequence({
      now: () => performance.now(),
      scheduleFrame: (cb) => {
        rafCancelRef.current = requestAnimationFrame(cb);
      },
      generateDataset: () => {
        const t0 = performance.now();
        const dataset = generateBenchmarkDataset(entityCount, DEFAULT_BENCHMARK_SEED);
        return {
          dataset,
          generationMs: performance.now() - t0,
          bufferBytes: computeDatasetBufferBytes(dataset),
        };
      },
      prepareAndFirstDraw: (dataset) => {
        datasetRef.current = dataset;
        resizeCanvasAndFit();
        return drawScene(-1, officialMask);
      },
      runHitTestBatch: (dataset) => {
        const queries = generateHitTestQueries(OFFICIAL_HIT_TEST_SAMPLES, 9001);
        const samples: number[] = [];
        let hits = 0;
        for (let i = 0; i < queries.length; i += 1) {
          const q = queries[i];
          const t0 = performance.now();
          const hit = hitTestEntity(dataset, q.worldX, q.worldY, q.toleranceMm, officialMask);
          samples.push(performance.now() - t0);
          if (hit >= 0) hits += 1;
        }
        return {
          stats: summarizeSamples(samples),
          hitRatePct: (hits / queries.length) * 100,
        };
      },
      startInteractionLongTaskTracker: () => createBrowserLongTaskTracker(),
      renderStressFrame: (_dataset, frameIndex, totalFrames) => {
        const phase = frameIndex / totalFrames;
        const zoomFactor = frameIndex < totalFrames / 2 ? 1.012 : 1 / 1.012;
        cameraRef.current.scale = Math.max(0.3, Math.min(12, cameraRef.current.scale * zoomFactor));
        cameraRef.current.offsetX += Math.sin(phase * Math.PI * 6) * 5;
        cameraRef.current.offsetY += Math.cos(phase * Math.PI * 4) * 3.5;
        return drawScene(-1, officialMask);
      },
      totalFrames: OFFICIAL_STRESS_FRAMES,
      isCancelled: () => activeRunIdRef.current !== runId,
      onComplete: (res) => {
        rafCancelRef.current = null;
        if (restoreMaskRef.current) {
          const prev = restoreMaskRef.current;
          restoreMaskRef.current = null;
          setVisibleLayers(prev);
        }
        setReport({
          runTimestampUtc: new Date().toISOString(),
          environmentType: detectRuntimeEnvironment(),
          benchmarkScope: 'synthetic_canvas_rendering_only_not_dxf_import',
          entityCount,
          seed: DEFAULT_BENCHMARK_SEED,
          stressFrames: OFFICIAL_STRESS_FRAMES,
          hitTestQueries: OFFICIAL_HIT_TEST_SAMPLES,
          layersVisibleDuringRun: [...officialMask],
          allSixLayersEnabled: areAllLayersVisible(officialMask, LAYER_COUNT),
          layersWereTemporarilyForced: forcedAllVisible,
          datasetGenerationMs: res.datasetGenerationMs,
          firstDrawMs: res.firstDrawMs,
          initialLoadToPresentedMs: res.initialLoadToPresentedMs,
          rafIntervalStats: res.rafIntervalStats,
          drawExecStats: res.drawExecStats,
          hitTestBatchStats: res.hitTestResult.stats,
          hitTestHitRatePct: res.hitTestResult.hitRatePct,
          longTaskSupported: res.longTasks.supported,
          longTasksOver200Ms: res.longTasks.over200Ms,
          longTasksOver50Ms: res.longTasks.over50Ms,
          geometryBufferBytes: res.geometryBufferBytes,
          rendererRssMb: null,
        });
        setIsRunning(false);
      },
    });
  }, [drawScene, entityCount, isRunning, resizeCanvasAndFit, visibleLayers]);

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    dragRef.current = { active: true, lastX: e.clientX, lastY: e.clientY };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (isRunning) return;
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
    if (isRunning) return;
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
    if (isRunning) return;
    setVisibleLayers((prev) => prev.map((v, i) => (i === idx ? !v : v)));
  };

  const exportJsonReport = () => {
    const payload = {
      schema: 'lasercalc.adr004.benchmark.v3',
      officialAcceptancePass: false,
      note: 'Synthetic Canvas 2D rendering benchmark only — does NOT validate DXF parsing/import performance. Do not mark ADR-004 PASS until measured on minimum-baseline Windows WebView2 hardware including total renderer RSS.',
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
  const longCmp = report.longTaskSupported
    ? compareMaxThreshold(report.longTasksOver200Ms, ADR004_THRESHOLDS.longTasksOver200Ms)
    : 'not_measured';
  const impliedFps =
    report.rafIntervalStats && report.rafIntervalStats.p95 > 0
      ? 1000 / report.rafIntervalStats.p95
      : null;

  const palette = theme === 'dark' ? LAYER_PALETTE_DARK : LAYER_PALETTE_LIGHT;

  return (
    <div
      className="space-y-6"
      data-testid="benchmark-report"
      data-report={JSON.stringify(report)}
    >
      <div className="flex flex-col gap-4 border-b border-slate-200 pb-5 dark:border-slate-800 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            ADR-004 · داده مصنوعی رندر Canvas (نه پارس DXF) · میز{' '}
            <span className="font-eng">900 × 600 mm</span> · seed{' '}
            <span className="font-eng">{DEFAULT_BENCHMARK_SEED}</span> · پیش‌نمایش مرورگر (غیررسمی)
          </p>
          <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
            آزمون کارایی رندر ۲۰٬۰۰۰ المان برداری
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            در اجرای آزمون کامل، هر ۶ لایه به‌صورت موقت فعال می‌شوند و پس از پایان به وضعیت قبلی
            بازمی‌گردند. بارگذاری اولیه، جست‌وجوی مکانی و حلقه ۱۲۰ فریم کاملاً جدا از هم سنجیده می‌شوند.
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
            data-testid="benchmark-run-full"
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
            {report.longTaskSupported && report.longTasksOver200Ms !== null
              ? report.longTasksOver200Ms
              : 'N/A'}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {report.longTaskSupported && report.longTasksOver50Ms !== null
              ? `بازه ۱۲۰ فریم · >50ms: ${report.longTasksOver50Ms}`
              : 'پشتیبانی‌نشده یا هنوز اجرا نشده'}
          </p>
          <p className={`mt-1 text-xs font-medium ${comparisonClass(longCmp)}`}>
            {report.longTaskSupported
              ? `${comparisonLabel(longCmp)} · آستانه مجاز: 0`
              : 'اندازه‌گیری‌نشده (در انتظار WebView2)'}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">مجموع حافظه RSS رندررها</p>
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
            {report.layersWereTemporarilyForced ? (
              <span className="text-amber-700 dark:text-amber-400">
                آخرین اجرا: هر ۶ لایه به‌صورت موقت فعال شدند
              </span>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="text-slate-500 dark:text-slate-400">لایه‌ها:</span>
            {Array.from({ length: LAYER_COUNT }, (_, idx) => (
              <button
                key={idx}
                type="button"
                disabled={isRunning}
                onClick={() => toggleLayer(idx)}
                className={`rounded border px-2 py-0.5 text-xs transition-opacity disabled:opacity-40 ${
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
            data-testid="benchmark-canvas"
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
            روش اندازه‌گیری مجموع حافظه RSS رندررهای WebView2
          </h2>
          <ol className="mt-3 list-decimal space-y-2 ps-5 text-xs leading-6 text-slate-600 dark:text-slate-400">
            <li>
              برنامه LaserCalc را با فیکسچر مصنوعی <span className="font-eng">20,000</span> المان باز
              کنید و آزمون <span className="font-eng">120</span> فریم را یک بار اجرا نمایید.
            </li>
            <li>
              همه پردازه‌های <span className="font-eng">msedgewebview2.exe</span> وابسته به{' '}
              <span className="font-eng">LaserCalc.exe</span> را با ستون{' '}
              <span className="font-eng">Command line</span> در Task Manager یا دستور PowerShell
              (در <span className="font-eng">ADR-004</span>) شناسایی کنید.
            </li>
            <li>
              مقدار <span className="font-eng">Active private working set</span> را برای{' '}
              <strong>مجموع همه</strong> پردازه‌های <span className="font-eng">--type=renderer</span>{' '}
              جمع بزنید و پردازه‌های <span className="font-eng">--type=gpu-process</span> و{' '}
              <span className="font-eng">browser</span> را جداگانه ثبت نمایید.
            </li>
          </ol>
          <p className="mt-3 border-t border-slate-200 pt-3 text-xs text-amber-700 dark:border-slate-800 dark:text-amber-400">
            وضعیت رسمی ADR-004: معلق — این آزمون فقط رندر Canvas مصنوعی را می‌سنجد و عملکرد پارس فایل
            DXF را پوشش نمی‌دهد.
          </p>
        </div>
      </section>
    </div>
  );
}
