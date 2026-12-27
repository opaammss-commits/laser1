import assert from 'node:assert/strict';
import {
  ADR004_THRESHOLDS,
  DEFAULT_BENCHMARK_SEED,
  OFFICIAL_ENTITY_COUNT,
  OFFICIAL_HIT_TEST_SAMPLES,
  OFFICIAL_LAYER_COUNT,
  OFFICIAL_STRESS_FRAMES,
  areAllLayersVisible,
  buildOfficialLayerMask,
  compareMaxThreshold,
  percentileNearestRank,
  runPhasedBenchmarkSequence,
  startScopedLongTaskTracker,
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
assert.equal(OFFICIAL_LAYER_COUNT, 6);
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

// 3. Threshold comparison (unsupported/null MUST NEVER pass!)
assert.equal(compareMaxThreshold(null, 0), 'not_measured');
assert.equal(compareMaxThreshold(null, 33.3), 'not_measured');
assert.equal(compareMaxThreshold(18.5, 33.3), 'within_limit');
assert.equal(compareMaxThreshold(33.3, 33.3), 'within_limit');
assert.equal(compareMaxThreshold(33.4, 33.3), 'exceeds_limit');

// 4. Regression test: Six-layer official-run mask enforcement
const fullMask = buildOfficialLayerMask(LAYER_COUNT);
assert.equal(fullMask.length, 6);
assert.equal(areAllLayersVisible(fullMask), true);
const incompleteMask = [...fullMask];
incompleteMask[3] = false;
assert.equal(areAllLayersVisible(incompleteMask), false);
assert.equal(areAllLayersVisible([true, true, true]), false);

// 5. Regression test: Long-task observer lifecycle & failure handling
// 5a. Unsupported environment -> supported=false, nulls (never 0)
const unsupported = startScopedLongTaskTracker(undefined, () => {
  throw new Error('should not construct');
});
assert.equal(unsupported.isSupported(), false);
assert.deepEqual(unsupported.stopAndRead(), {
  supported: false,
  over200Ms: null,
  over50Ms: null,
});

// 5b. observe() throws -> supported=false, nulls (never 0)
const throwing = startScopedLongTaskTracker(['longtask'], () => ({
  observe: () => {
    throw new Error('observe rejected');
  },
  disconnect: () => {},
}));
assert.equal(throwing.isSupported(), false);
assert.deepEqual(throwing.stopAndRead(), {
  supported: false,
  over200Ms: null,
  over50Ms: null,
});

// 5c. Working observer -> records live callbacks + flushed takeRecords() + calls disconnect()
let disconnected = false;
let emitCallback = null;
const working = startScopedLongTaskTracker(['longtask'], (onEntries) => {
  emitCallback = onEntries;
  return {
    observe: () => {},
    takeRecords: () => [{ duration: 240 }],
    disconnect: () => {
      disconnected = true;
    },
  };
});
assert.equal(working.isSupported(), true);
emitCallback([{ duration: 80 }, { duration: 215 }]);
const ltResult = working.stopAndRead();
assert.equal(disconnected, true);
assert.deepEqual(ltResult, { supported: true, over200Ms: 2, over50Ms: 3 });
assert.equal(compareMaxThreshold(ltResult.over200Ms, ADR004_THRESHOLDS.longTasksOver200Ms), 'exceeds_limit');

// 6. Regression test: Hit-test duration MUST NOT contaminate initialLoadToPresentedMs,
// and long-task observer MUST wrap strictly the 120-frame stress window.
function runFakeClockSequence(hitTestCostMs) {
  let clock = 100;
  let rafQueue = [];
  const events = [];
  let completed = null;

  runPhasedBenchmarkSequence({
    now: () => clock,
    scheduleFrame: (cb) => {
      rafQueue.push(cb);
    },
    generateDataset: () => {
      events.push('gen');
      clock += 20;
      return { dataset: { id: 'mock' }, generationMs: 20, bufferBytes: 440000 };
    },
    prepareAndFirstDraw: () => {
      events.push('firstDraw');
      clock += 15;
      return 15;
    },
    runHitTestBatch: () => {
      events.push('hitTest');
      clock += hitTestCostMs; // Intentionally huge cost to catch timing contamination!
      return { count: 500 };
    },
    startInteractionLongTaskTracker: () => {
      events.push('ltStart');
      return {
        isSupported: () => true,
        stopAndRead: () => {
          events.push('ltStop');
          return { supported: true, over200Ms: 0, over50Ms: 0 };
        },
      };
    },
    renderStressFrame: () => {
      events.push('frame');
      clock += 10;
      return 10;
    },
    totalFrames: 120,
    isCancelled: () => false,
    onComplete: (res) => {
      completed = res;
    },
  });

  while (rafQueue.length > 0) {
    const next = rafQueue.shift();
    clock += 16.6;
    next(clock);
  }
  return { events, completed };
}

const fastRun = runFakeClockSequence(0);
const slowHitRun = runFakeClockSequence(250);
assert.ok(fastRun.completed && slowHitRun.completed);
assert.equal(
  slowHitRun.completed.initialLoadToPresentedMs,
  fastRun.completed.initialLoadToPresentedMs,
  'Hit-test duration must NEVER contaminate initialLoadToPresentedMs',
);
assert.deepEqual(slowHitRun.events.slice(0, 4), ['gen', 'firstDraw', 'hitTest', 'ltStart']);
assert.equal(slowHitRun.events[slowHitRun.events.length - 1], 'ltStop');
assert.equal(slowHitRun.events.filter((e) => e === 'frame').length, 121);
assert.equal(slowHitRun.completed.rafIntervalStats.count, 120);

// 7. Deterministic 20,000-entity fixture reproducibility
const dsA = generateBenchmarkDataset(OFFICIAL_ENTITY_COUNT, DEFAULT_BENCHMARK_SEED);
const dsB = generateBenchmarkDataset(OFFICIAL_ENTITY_COUNT, DEFAULT_BENCHMARK_SEED);
assert.equal(dsA.count, 20000);
assert.deepEqual(dsA.kind, dsB.kind);
assert.deepEqual(dsA.layer, dsB.layer);
assert.deepEqual(dsA.x1, dsB.x1);
assert.deepEqual(dsA.y1, dsB.y1);

// 8. All entities span all 6 layers and stay inside the 900 x 600 mm bed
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

// 9. Buffer footprint sanity & hit-test determinism / visibility mask
const bufferBytes = computeDatasetBufferBytes(dsA);
assert.ok(bufferBytes >= 20000 * 22);
const queriesA = generateHitTestQueries(OFFICIAL_HIT_TEST_SAMPLES);
const queriesB = generateHitTestQueries(OFFICIAL_HIT_TEST_SAMPLES);
assert.deepEqual(queriesA, queriesB);
const sampleCenter = getEntityCenter(dsA, 1234);
const found = hitTestEntity(dsA, sampleCenter.x, sampleCenter.y, 1.0);
assert.ok(found >= 0);
const hiddenLayer = dsA.layer[found];
const mask = buildOfficialLayerMask(LAYER_COUNT);
mask[hiddenLayer] = false;
const foundAfterHide = hitTestEntity(dsA, sampleCenter.x, sampleCenter.y, 1.0, mask);
if (foundAfterHide >= 0) {
  assert.notEqual(dsA.layer[foundAfterHide], hiddenLayer);
}

console.log(
  `Benchmark tests passed: isolation verified, LT lifecycle verified, 6-layer mask verified, 20k determinism & ${OFFICIAL_HIT_TEST_SAMPLES} hit-test queries OK.`,
);
