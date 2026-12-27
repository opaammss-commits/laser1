/**
 * Pure statistical and threshold helpers for the ADR-004 20,000-entity DXF benchmark.
 * Zero DOM dependencies so every calculation is directly unit-testable in Node CI.
 */

export const DEFAULT_BENCHMARK_SEED = 2026;
export const OFFICIAL_ENTITY_COUNT = 20000;
export const OFFICIAL_STRESS_FRAMES = 120;
export const OFFICIAL_HIT_TEST_SAMPLES = 500;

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
