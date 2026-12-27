import assert from 'node:assert/strict';
import {
  ADR004_THRESHOLDS,
  DEFAULT_BENCHMARK_SEED,
  OFFICIAL_ENTITY_COUNT,
  OFFICIAL_HIT_TEST_SAMPLES,
  OFFICIAL_STRESS_FRAMES,
  compareMaxThreshold,
  percentileNearestRank,
  summarizeSamples,
} from '../../src/lib/benchmarkStats.ts';
import {
  BED_HEIGHT_MM,
  BED_WIDTH_MM,
  LAYER_COUNT,
  computeDatasetBufferBytes,
  generateBenchmarkDataset,
  generateHitTestQueries,
  getEntityCenter,
  hitTestEntity,
} from '../../src/lib/dxfBenchmark.ts';

// 1. ADR-004 constants must never be weakened
assert.equal(OFFICIAL_ENTITY_COUNT, 20000);
assert.equal(OFFICIAL_STRESS_FRAMES, 120);
assert.equal(ADR004_THRESHOLDS.initialLoadMs, 500);
assert.equal(ADR004_THRESHOLDS.p95FrameIntervalMs, 33.3);
assert.equal(ADR004_THRESHOLDS.hitTestP95Ms, 16);
assert.equal(ADR004_THRESHOLDS.longTasksOver200Ms, 0);
assert.equal(ADR004_THRESHOLDS.rendererMemoryMb, 250);

// 2. Statistics helpers (nearest-rank percentile & summary)
const empty = summarizeSamples([]);
assert.equal(empty.count, 0);
assert.equal(empty.p95, 0);

const seq = Array.from({ length: 100 }, (_, i) => i + 1);
assert.equal(percentileNearestRank(seq, 0.5), 50);
assert.equal(percentileNearestRank(seq, 0.95), 95);
assert.equal(percentileNearestRank(seq, 1.0), 100);
const stats = summarizeSamples([30, 10, 20, 40, 50]);
assert.equal(stats.count, 5);
assert.equal(stats.min, 10);
assert.equal(stats.max, 50);
assert.equal(stats.mean, 30);
assert.equal(stats.median, 30);
assert.equal(stats.p95, 50);

// 3. Threshold comparison
assert.equal(compareMaxThreshold(null, 33.3), 'not_measured');
assert.equal(compareMaxThreshold(18.5, 33.3), 'within_limit');
assert.equal(compareMaxThreshold(33.3, 33.3), 'within_limit');
assert.equal(compareMaxThreshold(33.4, 33.3), 'exceeds_limit');

// 4. Deterministic 20,000-entity fixture reproducibility
const dsA = generateBenchmarkDataset(OFFICIAL_ENTITY_COUNT, DEFAULT_BENCHMARK_SEED);
const dsB = generateBenchmarkDataset(OFFICIAL_ENTITY_COUNT, DEFAULT_BENCHMARK_SEED);
assert.equal(dsA.count, 20000);
assert.deepEqual(dsA.kind, dsB.kind);
assert.deepEqual(dsA.layer, dsB.layer);
assert.deepEqual(dsA.x1, dsB.x1);
assert.deepEqual(dsA.y1, dsB.y1);

// 5. All entities span all 6 layers and stay inside the 900 x 600 mm bed
const layerCounts = new Array(LAYER_COUNT).fill(0);
let indexedCount = 0;
for (let i = 0; i < dsA.count; i += 1) {
  assert.ok(dsA.layer[i] >= 0 && dsA.layer[i] < LAYER_COUNT);
  layerCounts[dsA.layer[i]] += 1;
  const c = getEntityCenter(dsA, i);
  assert.ok(c.x >= 0 && c.x <= BED_WIDTH_MM, `Entity ${i} x out of bed: ${c.x}`);
  assert.ok(c.y >= 0 && c.y <= BED_HEIGHT_MM, `Entity ${i} y out of bed: ${c.y}`);
}
for (let l = 0; l < LAYER_COUNT; l += 1) {
  assert.ok(layerCounts[l] > 2000, `Layer ${l} unexpectedly sparse: ${layerCounts[l]}`);
}
for (const bucket of dsA.cellBuckets) {
  indexedCount += bucket.length;
}
assert.equal(indexedCount, dsA.count, 'Spatial index must contain every entity exactly once');

// 6. Buffer footprint sanity (20,000 entities * (1+1+4*4+4 bytes) ~= 440 KB)
const bufferBytes = computeDatasetBufferBytes(dsA);
assert.ok(bufferBytes >= 20000 * 22, `Unexpectedly small buffer byte count: ${bufferBytes}`);

// 7. Deterministic hit-test queries & layer visibility filter
const queriesA = generateHitTestQueries(OFFICIAL_HIT_TEST_SAMPLES);
const queriesB = generateHitTestQueries(OFFICIAL_HIT_TEST_SAMPLES);
assert.deepEqual(queriesA, queriesB);
assert.equal(queriesA.length, OFFICIAL_HIT_TEST_SAMPLES);

const sampleIdx = 1234;
const sampleCenter = getEntityCenter(dsA, sampleIdx);
const found = hitTestEntity(dsA, sampleCenter.x, sampleCenter.y, 1.0);
assert.ok(found >= 0, 'Expected exact hit at entity center');
const hiddenLayer = dsA.layer[found];
const mask = new Array(LAYER_COUNT).fill(true);
mask[hiddenLayer] = false;
const foundAfterHide = hitTestEntity(dsA, sampleCenter.x, sampleCenter.y, 1.0, mask);
if (foundAfterHide >= 0) {
  assert.notEqual(dsA.layer[foundAfterHide], hiddenLayer);
}

console.log(
  `Benchmark tests passed: 20k determinism, 6 layers, buffer=${bufferBytes}B, ${OFFICIAL_HIT_TEST_SAMPLES} hit-test queries.`,
);
