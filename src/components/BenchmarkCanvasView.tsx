import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  BED_HEIGHT_MM,
  BED_WIDTH_MM,
  ENTITY_ARC,
  ENTITY_CIRCLE,
  ENTITY_LINE,
  ENTITY_RECT,
  LAYER_PALETTE_DARK,
  LAYER_PALETTE_LIGHT,
  generateBenchmarkDataset,
  hitTestEntity,
} from '../lib/dxfBenchmark';
import { formatEngNumber, formatUiNumber, type ThemeMode } from '../lib/formatters';

interface BenchmarkCanvasViewProps {
  theme: ThemeMode;
}

interface BenchmarkMetrics {
  initialRenderMs: number;
  p95FrameMs: number;
  hitTestMs: number;
  longTasksCount: number;
  hoveredEntityId: number;
  cursorWorldMm: { x: number; y: number } | null;
}

export function BenchmarkCanvasView({ theme }: BenchmarkCanvasViewProps) {
  const [entityCount, setEntityCount] = useState<number>(20000);
  const [isStressRunning, setIsStressRunning] = useState(false);
  const [metrics, setMetrics] = useState<BenchmarkMetrics>({
    initialRenderMs: 0,
    p95FrameMs: 0,
    hitTestMs: 0,
    longTasksCount: 0,
    hoveredEntityId: -1,
    cursorWorldMm: null,
  });

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cameraRef = useRef({ scale: 1, offsetX: 30, offsetY: 30 });
  const dragRef = useRef<{ active: boolean; lastX: number; lastY: number }>({
    active: false,
    lastX: 0,
    lastY: 0,
  });
  const frameTimesRef = useRef<number[]>([]);
  const rafPendingRef = useRef<boolean>(false);

  const dataset = useMemo(() => generateBenchmarkDataset(entityCount, 2026), [entityCount]);

  const computeP95 = (samples: number[]): number => {
    if (samples.length === 0) return 0;
    const sorted = [...samples].sort((a, b) => a - b);
    const idx = Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95));
    return sorted[idx];
  };

  const draw = useCallback(
    (recordFrame: boolean, highlightIdx = -1) => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;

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

      // Bed boundary (900 x 600 mm)
      ctx.strokeStyle = theme === 'dark' ? '#475569' : '#94a3b8';
      ctx.lineWidth = Math.max(0.5, 1.2 / scale);
      ctx.strokeRect(0, 0, BED_WIDTH_MM, BED_HEIGHT_MM);

      // Batch paths per layer to minimize state switches & maximize Canvas 2D throughput
      ctx.lineWidth = Math.max(0.25, 0.9 / scale);
      for (let l = 0; l < 6; l += 1) {
        ctx.beginPath();
        ctx.strokeStyle = palette[l];
        for (let i = 0; i < dataset.count; i += 1) {
          if (dataset.layer[i] !== l) continue;
          const k = dataset.kind[i];
          if (k === ENTITY_LINE) {
            ctx.moveTo(dataset.x1[i], dataset.y1[i]);
            ctx.lineTo(dataset.x2[i], dataset.y2[i]);
          } else if (k === ENTITY_RECT) {
            ctx.rect(dataset.x1[i], dataset.y1[i], dataset.x2[i], dataset.y2[i]);
          } else if (k === ENTITY_CIRCLE) {
            const cx = dataset.x1[i];
            const cy = dataset.y1[i];
            const r = dataset.x2[i];
            ctx.moveTo(cx + r, cy);
            ctx.arc(cx, cy, r, 0, Math.PI * 2);
          } else if (k === ENTITY_ARC) {
            const cx = dataset.x1[i];
            const cy = dataset.y1[i];
            const r = dataset.x2[i];
            const start = dataset.y2[i];
            ctx.moveTo(cx + Math.cos(start) * r, cy + Math.sin(start) * r);
            ctx.arc(cx, cy, r, start, start + Math.PI * 0.85);
          }
        }
        ctx.stroke();
      }

      if (highlightIdx >= 0 && highlightIdx < dataset.count) {
        const k = dataset.kind[highlightIdx];
        ctx.beginPath();
        ctx.strokeStyle = theme === 'dark' ? '#ffffff' : '#0f172a';
        ctx.lineWidth = Math.max(1, 2.5 / scale);
        if (k === ENTITY_LINE) {
          ctx.moveTo(dataset.x1[highlightIdx], dataset.y1[highlightIdx]);
          ctx.lineTo(dataset.x2[highlightIdx], dataset.y2[highlightIdx]);
        } else if (k === ENTITY_RECT) {
          ctx.rect(
            dataset.x1[highlightIdx],
            dataset.y1[highlightIdx],
            dataset.x2[highlightIdx],
            dataset.y2[highlightIdx],
          );
        } else if (k === ENTITY_CIRCLE) {
          ctx.arc(dataset.x1[highlightIdx], dataset.y1[highlightIdx], dataset.x2[highlightIdx], 0, Math.PI * 2);
        } else {
          const s = dataset.y2[highlightIdx];
          ctx.arc(dataset.x1[highlightIdx], dataset.y1[highlightIdx], dataset.x2[highlightIdx], s, s + Math.PI * 0.85);
        }
        ctx.stroke();
      }

      ctx.restore();
      const elapsed = performance.now() - t0;

      if (recordFrame) {
        frameTimesRef.current.push(elapsed);
        if (frameTimesRef.current.length > 120) {
          frameTimesRef.current.shift();
        }
      }
      return elapsed;
    },
    [dataset, theme],
  );

  const fitToView = useCallback(() => {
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

    frameTimesRef.current = [];
    const elapsed = draw(false) ?? 0;
    setMetrics((prev) => ({
      ...prev,
      initialRenderMs: elapsed,
      p95FrameMs: elapsed,
    }));
  }, [draw]);

  useEffect(() => {
    fitToView();
    const onResize = () => fitToView();
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, [fitToView]);

  useEffect(() => {
    if (typeof PerformanceObserver === 'undefined') return;
    let observer: PerformanceObserver | null = null;
    try {
      observer = new PerformanceObserver((list) => {
        const longCount = list.getEntries().filter((e) => e.duration > 200).length;
        if (longCount > 0) {
          setMetrics((prev) => ({ ...prev, longTasksCount: prev.longTasksCount + longCount }));
        }
      });
      observer.observe({ entryTypes: ['longtask'] });
    } catch {
      observer = null;
    }
    return () => observer?.disconnect();
  }, []);

  const scheduleDraw = useCallback(
    (highlightIdx = -1) => {
      if (rafPendingRef.current) return;
      rafPendingRef.current = true;
      requestAnimationFrame(() => {
        rafPendingRef.current = false;
        draw(true, highlightIdx);
        setMetrics((prev) => ({
          ...prev,
          p95FrameMs: computeP95(frameTimesRef.current),
        }));
      });
    },
    [draw],
  );

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    dragRef.current = { active: true, lastX: e.clientX, lastY: e.clientY };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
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
    const hit = hitTestEntity(dataset, wx, wy, Math.max(4, 10 / cameraRef.current.scale));
    const hitMs = performance.now() - t0;

    setMetrics((prev) => ({
      ...prev,
      hitTestMs: hitMs,
      hoveredEntityId: hit,
      cursorWorldMm: { x: wx, y: wy },
    }));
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

  const runPanZoomStressTest = () => {
    if (isStressRunning) return;
    setIsStressRunning(true);
    frameTimesRef.current = [];
    setMetrics((prev) => ({ ...prev, longTasksCount: 0 }));
    const totalFrames = 60;
    let step = 0;

    const tick = () => {
      const phase = step / totalFrames;
      const factor = step < 30 ? 1.02 : 1 / 1.02;
      cameraRef.current.scale = Math.max(0.3, Math.min(10, cameraRef.current.scale * factor));
      cameraRef.current.offsetX += Math.sin(phase * Math.PI * 4) * 6;
      cameraRef.current.offsetY += Math.cos(phase * Math.PI * 4) * 4;
      draw(true, -1);
      step += 1;
      if (step < totalFrames) {
        requestAnimationFrame(tick);
      } else {
        setMetrics((prev) => ({
          ...prev,
          p95FrameMs: computeP95(frameTimesRef.current),
        }));
        setIsStressRunning(false);
      }
    };
    requestAnimationFrame(tick);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 border-b border-slate-200 pb-5 dark:border-slate-800 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            ADR-004 · میز مرجع <span className="font-eng">900 × 600 mm</span> · رندر Canvas 2D
          </p>
          <h1 className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
            آزمون کارایی رندر ۲۰٬۰۰۰ المان برداری
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            با کشیدن ماوس جابه‌جا شوید، با اسکرول بزرگ‌نمایی کنید یا آزمون خودکار حرکت را اجرا نمایید.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-900">
            {[5000, 10000, 20000].map((val) => (
              <button
                key={val}
                type="button"
                onClick={() => setEntityCount(val)}
                className={`whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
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
            onClick={fitToView}
            className="whitespace-nowrap rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            نمای کامل میز
          </button>

          <button
            type="button"
            onClick={runPanZoomStressTest}
            disabled={isStressRunning}
            className="whitespace-nowrap rounded-lg bg-orange-600 px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-orange-500 disabled:opacity-60"
          >
            {isStressRunning ? 'در حال اندازه‌گیری...' : 'اجرای تست ۶۰ فریم'}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">زمان رندر اولیه</p>
          <p className="font-eng mt-1.5 text-xl font-semibold text-slate-900 dark:text-slate-100">
            {formatEngNumber(metrics.initialRenderMs, 1)} ms
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            هدف حداقل: <span className="font-eng">&le; 500 ms</span>
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">زمان فریم p95 در حرکت</p>
          <p className="font-eng mt-1.5 text-xl font-semibold text-slate-900 dark:text-slate-100">
            {formatEngNumber(metrics.p95FrameMs, 1)} ms
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            هدف حداقل: <span className="font-eng">&le; 33.3 ms</span>
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">پاسخ تشخیص کلیک/اشاره‌گر</p>
          <p className="font-eng mt-1.5 text-xl font-semibold text-slate-900 dark:text-slate-100">
            {formatEngNumber(metrics.hitTestMs, 2)} ms
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            هدف حداقل: <span className="font-eng">&le; 16 ms</span>
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">وقفه‌های بلند (&gt; ۲۰۰ میلی‌ثانیه)</p>
          <p className="font-eng mt-1.5 text-xl font-semibold text-slate-900 dark:text-slate-100">
            {metrics.longTasksCount}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            هدف: <span className="font-eng">0</span>
          </p>
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-2.5 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
          <span>
            مختصات نشانگر:{' '}
            <span className="font-eng text-slate-900 dark:text-slate-100">
              {metrics.cursorWorldMm
                ? `${formatEngNumber(metrics.cursorWorldMm.x, 1)}, ${formatEngNumber(metrics.cursorWorldMm.y, 1)} mm`
                : '—'}
            </span>
          </span>
          <span>
            المان انتخابی:{' '}
            <span className="font-eng text-slate-900 dark:text-slate-100">
              {metrics.hoveredEntityId >= 0 ? `#${metrics.hoveredEntityId}` : 'هیچ'}
            </span>
          </span>
        </div>
        <div ref={containerRef} className="relative h-[460px] w-full select-none">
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
    </div>
  );
}
