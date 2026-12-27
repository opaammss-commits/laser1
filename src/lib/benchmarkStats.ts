/**
 * Pure statistical, lifecycle, layer-enforcement, and threshold helpers
 * for the ADR-004 20,000-entity synthetic Canvas benchmark.
 * Zero DOM dependencies so every invariant is directly unit-testable in Node CI.
 */

export const DEFAULT_BENCHMARK_SEED = 2026;
export const OFFICIAL_ENTITY_COUNT = 20000;
export const OFFICIAL_STRESS_FRAMES = 120;
export const OFFICIAL_HIT_TEST_SAMPLES = 500;
export const OFFICIAL_LAYER_COUNT = 6;

export const ADR004_THRESHOLDS = {
  initialLoadMs: 500,
  initialLoadRecommendedMs: 200,
  p95FrameIntervalMs: 33.3,
  p95FrameIntervalRecommendedMs: 16.7,
  hitTestP95Ms: 16,
  hitTestRecommendedMs: 4,
  longTasksOver200Ms: 0,
  rendererMemoryMb: 250,
} as const;

export interface SampleStats {
  count: number;
  min: number;
  mean: number;
  median: number;
  p95: number;
  max: number;
}

/** Nearest-rank percentile (p in [0, 1]). Returns 0 for empty input. */
export function percentileNearestRank(sortedAsc: readonly number[], p: number): number {
  const n = sortedAsc.length;
  if (n === 0) return 0;
  if (p <= 0) return sortedAsc[0];
  if (p >= 1) return sortedAsc[n - 1];
  const rank = Math.ceil(n * p);
  const index = Math.max(0, Math.min(n - 1, rank - 1));
  return sortedAsc[index];
}

export function summarizeSamples(samples: readonly number[]): SampleStats {
  const count = samples.length;
  if (count === 0) {
    return { count: 0, min: 0, mean: 0, median: 0, p95: 0, max: 0 };
  }
  const sorted = [...samples].sort((a, b) => a - b);
  let sum = 0;
  for (let i = 0; i < count; i += 1) {
    sum += sorted[i];
  }
  return {
    count,
    min: sorted[0],
    mean: sum / count,
    median: percentileNearestRank(sorted, 0.5),
    p95: percentileNearestRank(sorted, 0.95),
    max: sorted[count - 1],
  };
}

export type ThresholdComparison = 'within_limit' | 'exceeds_limit' | 'not_measured';

/** Compare a single measurement against a maximum allowed limit (never claims official hardware PASS). */
export function compareMaxThreshold(value: number | null, limit: number): ThresholdComparison {
  if (value === null || !Number.isFinite(value)) return 'not_measured';
  return value <= limit ? 'within_limit' : 'exceeds_limit';
}

/** Returns true only when every required layer index is enabled. */
export function areAllLayersVisible(
  mask: readonly boolean[],
  expectedCount = OFFICIAL_LAYER_COUNT,
): boolean {
  if (mask.length !== expectedCount) return false;
  for (let i = 0; i < expectedCount; i += 1) {
    if (!mask[i]) return false;
  }
  return true;
}

/** Create the canonical all-visible mask required for official ADR-004 runs. */
export function buildOfficialLayerMask(expectedCount = OFFICIAL_LAYER_COUNT): boolean[] {
  return Array.from({ length: expectedCount }, () => true);
}

export interface LongTaskResult {
  supported: boolean;
  over200Ms: number | null;
  over50Ms: number | null;
}

export interface ObserverLike {
  observe: (options: { entryTypes: string[] }) => void;
  takeRecords?: () => Array<{ duration: number }>;
  disconnect: () => void;
}

export interface ScopedLongTaskTracker {
  isSupported: () => boolean;
  stopAndRead: () => LongTaskResult;
}

/**
 * Starts a scoped long-task observer immediately before the 120-frame interaction window.
 * Reports supported=true ONLY if both construction and observe() succeed without throwing.
 */
export function startScopedLongTaskTracker(
  supportedEntryTypes: readonly string[] | undefined,
  createObserver: (onEntries: (entries: Array<{ duration: number }>) => void) => ObserverLike,
): ScopedLongTaskTracker {
  let over200 = 0;
  let over50 = 0;
  let observer: ObserverLike | null = null;
  let started = false;

  const record = (entries: Array<{ duration: number }>) => {
    for (let i = 0; i < entries.length; i += 1) {
      const d = entries[i].duration;
      if (d > 200) over200 += 1;
      if (d > 50) over50 += 1;
    }
  };

  if (Array.isArray(supportedEntryTypes) && supportedEntryTypes.includes('longtask')) {
    try {
      const obs = createObserver(record);
      obs.observe({ entryTypes: ['longtask'] });
      observer = obs;
      started = true;
    } catch {
      observer = null;
      started = false;
    }
  }

  return {
    isSupported: () => started,
    stopAndRead: () => {
      if (!started || !observer) {
        return { supported: false, over200Ms: null, over50Ms: null };
      }
      try {
        if (typeof observer.takeRecords === 'function') {
          record(observer.takeRecords());
        }
      } catch {
        // Ignore takeRecords errors on partial implementations, still disconnect cleanly
      }
      try {
        observer.disconnect();
      } catch {
        // ignore disconnect errors
      }
      observer = null;
      return { supported: true, over200Ms: over200, over50Ms: over50 };
    },
  };
}

export interface PhasedBenchmarkHooks<TDataset, THitResult> {
  now: () => number;
  scheduleFrame: (cb: (timestamp: number) => void) => void;
  generateDataset: () => { dataset: TDataset; generationMs: number; bufferBytes: number };
  prepareAndFirstDraw: (dataset: TDataset) => number;
  runHitTestBatch: (dataset: TDataset) => THitResult;
  startInteractionLongTaskTracker: () => ScopedLongTaskTracker;
  renderStressFrame: (dataset: TDataset, frameIndex: number, totalFrames: number) => number;
  totalFrames: number;
  isCancelled: () => boolean;
  onComplete: (result: {
    datasetGenerationMs: number;
    firstDrawMs: number;
    initialLoadToPresentedMs: number;
    geometryBufferBytes: number;
    hitTestResult: THitResult;
    rafIntervalStats: SampleStats;
    drawExecStats: SampleStats;
    longTasks: LongTaskResult;
  }) => void;
}

/**
 * Enforces strict phase isolation so later benchmark steps can NEVER contaminate earlier timings:
 *   Phase A: Initial load (dataset gen -> canvas setup/first draw -> double rAF presented)
 *   Phase B: Repeated hit-test batch (runs strictly AFTER initialLoadToPresentedMs is finalized)
 *   Phase C: 120-frame pan/zoom interaction window with scoped long-task observer
 */
export function runPhasedBenchmarkSequence<TDataset, THitResult>(
  hooks: PhasedBenchmarkHooks<TDataset, THitResult>,
): void {
  const tInitStart = hooks.now();
  const { dataset, generationMs, bufferBytes } = hooks.generateDataset();
  const firstDrawMs = hooks.prepareAndFirstDraw(dataset);

  // Phase A finishes strictly on the second rAF callback before ANY hit-testing begins
  hooks.scheduleFrame(() => {
    if (hooks.isCancelled()) return;
    hooks.scheduleFrame(() => {
      if (hooks.isCancelled()) return;
      const initialLoadToPresentedMs = hooks.now() - tInitStart;

      // Phase B: Hit-test batch executes strictly AFTER Phase A timing is frozen
      const hitTestResult = hooks.runHitTestBatch(dataset);

      // Phase C: Long-task observer wraps ONLY the scripted 120-frame pan/zoom sequence
      const longTaskTracker = hooks.startInteractionLongTaskTracker();
      const rafIntervals: number[] = [];
      const drawExecTimes: number[] = [];
      let prevTs: number | null = null;
      let frameIndex = 0;

      const tick = (rafTs: number) => {
        if (hooks.isCancelled()) {
          longTaskTracker.stopAndRead();
          return;
        }
        if (prevTs !== null) {
          rafIntervals.push(rafTs - prevTs);
        }
        prevTs = rafTs;

        drawExecTimes.push(hooks.renderStressFrame(dataset, frameIndex, hooks.totalFrames));
        frameIndex += 1;

        if (frameIndex <= hooks.totalFrames) {
          hooks.scheduleFrame(tick);
        } else {
          const longTasks = longTaskTracker.stopAndRead();
          hooks.onComplete({
            datasetGenerationMs: generationMs,
            firstDrawMs,
            initialLoadToPresentedMs,
            geometryBufferBytes: bufferBytes,
            hitTestResult,
            rafIntervalStats: summarizeSamples(rafIntervals),
            drawExecStats: summarizeSamples(drawExecTimes),
            longTasks,
          });
        }
      };

      hooks.scheduleFrame(tick);
    });
  });
}
