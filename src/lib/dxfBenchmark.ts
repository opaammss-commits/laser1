/**
 * Deterministic 20,000-entity CAD fixture generator & spatial bucket index
 * implementing ADR-004 benchmark spec on a 900 x 600 mm Ruida bed.
 */

export const BED_WIDTH_MM = 900;
export const BED_HEIGHT_MM = 600;
export const LAYER_COUNT = 6;

export const ENTITY_LINE = 0;
export const ENTITY_RECT = 1;
export const ENTITY_CIRCLE = 2;
export const ENTITY_ARC = 3;

export interface CadBenchmarkDataset {
  seed: number;
  count: number;
  kind: Uint8Array;
  layer: Uint8Array;
  x1: Float32Array;
  y1: Float32Array;
  x2: Float32Array;
  y2: Float32Array;
  /** Spatial grid index (30 x 20 cells = 30mm cell size) storing entity indices. */
  gridCols: number;
  gridRows: number;
  cellBuckets: Int32Array[];
}

export interface HitTestQuery {
  worldX: number;
  worldY: number;
  toleranceMm: number;
}

export const LAYER_PALETTE_DARK = [
  '#f97316',
  '#38bdf8',
  '#a3e635',
  '#e2e8f0',
  '#facc15',
  '#f472b6',
];

export const LAYER_PALETTE_LIGHT = [
  '#c2410c',
  '#0369a1',
  '#4d7c0f',
  '#334155',
  '#a16207',
  '#be185d',
];

function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function generateBenchmarkDataset(count: number, seed = 2026): CadBenchmarkDataset {
  const rand = mulberry32(seed);
  const kind = new Uint8Array(count);
  const layer = new Uint8Array(count);
  const x1 = new Float32Array(count);
  const y1 = new Float32Array(count);
  const x2 = new Float32Array(count);
  const y2 = new Float32Array(count);

  const gridCols = 30;
  const gridRows = 20;
  const tempBuckets: number[][] = Array.from({ length: gridCols * gridRows }, () => []);

  for (let i = 0; i < count; i += 1) {
    const k = Math.floor(rand() * 4);
    const l = Math.floor(rand() * LAYER_COUNT);
    const cx = 15 + rand() * (BED_WIDTH_MM - 30);
    const cy = 15 + rand() * (BED_HEIGHT_MM - 30);
    const size = 2 + rand() * 14;

    kind[i] = k;
    layer[i] = l;
    if (k === ENTITY_LINE) {
      const angle = rand() * Math.PI * 2;
      x1[i] = cx - Math.cos(angle) * size * 0.5;
      y1[i] = cy - Math.sin(angle) * size * 0.5;
      x2[i] = cx + Math.cos(angle) * size * 0.5;
      y2[i] = cy + Math.sin(angle) * size * 0.5;
    } else if (k === ENTITY_RECT) {
      x1[i] = cx - size * 0.5;
      y1[i] = cy - size * 0.35;
      x2[i] = size;
      y2[i] = size * 0.7;
    } else if (k === ENTITY_CIRCLE) {
      x1[i] = cx;
      y1[i] = cy;
      x2[i] = size * 0.35;
      y2[i] = 0;
    } else {
      x1[i] = cx;
      y1[i] = cy;
      x2[i] = size * 0.45;
      y2[i] = rand() * Math.PI * 2;
    }

    const col = Math.max(0, Math.min(gridCols - 1, Math.floor((cx / BED_WIDTH_MM) * gridCols)));
    const row = Math.max(0, Math.min(gridRows - 1, Math.floor((cy / BED_HEIGHT_MM) * gridRows)));
    tempBuckets[row * gridCols + col].push(i);
  }

  return {
    seed,
    count,
    kind,
    layer,
    x1,
    y1,
    x2,
    y2,
    gridCols,
    gridRows,
    cellBuckets: tempBuckets.map((b) => Int32Array.from(b)),
  };
}

/** Exact typed-array byte footprint of geometry & spatial index buffers (NOT renderer RSS). */
export function computeDatasetBufferBytes(ds: CadBenchmarkDataset): number {
  let bytes =
    ds.kind.byteLength +
    ds.layer.byteLength +
    ds.x1.byteLength +
    ds.y1.byteLength +
    ds.x2.byteLength +
    ds.y2.byteLength;
  for (let i = 0; i < ds.cellBuckets.length; i += 1) {
    bytes += ds.cellBuckets[i].byteLength;
  }
  return bytes;
}

/** Deterministic set of world-space hit-test queries covering the 900 x 600 mm bed. */
export function generateHitTestQueries(sampleCount: number, seed = 9001): HitTestQuery[] {
  const rand = mulberry32(seed);
  const queries: HitTestQuery[] = new Array(sampleCount);
  for (let i = 0; i < sampleCount; i += 1) {
    queries[i] = {
      worldX: rand() * BED_WIDTH_MM,
      worldY: rand() * BED_HEIGHT_MM,
      toleranceMm: 8,
    };
  }
  return queries;
}

export function getEntityCenter(ds: CadBenchmarkDataset, idx: number): { x: number; y: number } {
  const k = ds.kind[idx];
  if (k === ENTITY_LINE) {
    return { x: (ds.x1[idx] + ds.x2[idx]) * 0.5, y: (ds.y1[idx] + ds.y2[idx]) * 0.5 };
  }
  if (k === ENTITY_RECT) {
    return { x: ds.x1[idx] + ds.x2[idx] * 0.5, y: ds.y1[idx] + ds.y2[idx] * 0.5 };
  }
  return { x: ds.x1[idx], y: ds.y1[idx] };
}

export function hitTestEntity(
  ds: CadBenchmarkDataset,
  worldX: number,
  worldY: number,
  toleranceMm: number,
  visibleLayers?: readonly boolean[],
): number {
  const col = Math.max(0, Math.min(ds.gridCols - 1, Math.floor((worldX / BED_WIDTH_MM) * ds.gridCols)));
  const row = Math.max(0, Math.min(ds.gridRows - 1, Math.floor((worldY / BED_HEIGHT_MM) * ds.gridRows)));

  let bestIdx = -1;
  let bestDistSq = toleranceMm * toleranceMm;

  for (let r = Math.max(0, row - 1); r <= Math.min(ds.gridRows - 1, row + 1); r += 1) {
    for (let c = Math.max(0, col - 1); c <= Math.min(ds.gridCols - 1, col + 1); c += 1) {
      const bucket = ds.cellBuckets[r * ds.gridCols + c];
      for (let b = 0; b < bucket.length; b += 1) {
        const idx = bucket[b];
        if (visibleLayers && !visibleLayers[ds.layer[idx]]) continue;
        const center = getEntityCenter(ds, idx);
        const dx = worldX - center.x;
        const dy = worldY - center.y;
        const dSq = dx * dx + dy * dy;
        if (dSq < bestDistSq) {
          bestDistSq = dSq;
          bestIdx = idx;
        }
      }
    }
  }
  return bestIdx;
}
