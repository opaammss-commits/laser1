# ADR-004: Frontend 20,000-Entity DXF Performance Acceptance Criteria

- **Status:** **PENDING — Not Passed.** Target criteria are approved; official acceptance requires measurement on the minimum-baseline Windows WebView2 hardware below. Browser-preview runs are strictly **non-official**.

## Reference Test Hardware

| Tier | CPU | RAM | GPU | Display | OS / Runtime |
|---|---|---|---|---|---|
| **Minimum Baseline (Acceptance Gate)** | 4-core x86_64 (e.g., Intel Core i5-8250U / AMD Ryzen 5 3500U class) | 8 GB | Integrated (Intel UHD 620 / Vega 8) | 1920×1080, 100–125% DPI | Windows 10/11 + WebView2 Evergreen |
| **Workshop Recommended** | 6-core x86_64 | 16 GB | Integrated or entry discrete | 1920×1080+ | Windows 11 + SSD |

## Deterministic Benchmark Fixture

- **20,000 mixed 2D entities** (`seed = 2026`) inside a `900 × 600 mm` Ruida RD6332 bed envelope across **6 user-configurable layers** (all enabled during official runs):
  - Lines, rectangles, circles, and circular arcs stored in typed arrays (`Uint8Array` / `Float32Array`) with a `30 × 20` spatial grid index (`Int32Array` buckets).
- Rendered via layered **HTML5 Canvas 2D** (never 20,000 SVG DOM nodes).

## Measurable Pass / Fail Targets & Exact Definitions

| Metric | Minimum Baseline (Pass/Fail) | Recommended Target | Exact Measurement Method |
|---|---|---|---|
| **Initial load + first complete frame** | **≤ 500 ms** | ≤ 200 ms | `datasetGenerationMs` (PRNG + typed arrays + spatial index) and `firstDrawMs` (synchronous Canvas draw) reported separately; gate evaluates end-to-end time from benchmark init through **double `requestAnimationFrame`** presentation. |
| **Pan / Zoom steady-state frame interval (p95)** | **≤ 33.3 ms (≥ 30 FPS)** | ≤ 16.7 ms (≥ 60 FPS) | **≥ 120 consecutive `requestAnimationFrame` callbacks** during scripted pan/zoom. Reports **actual `rAF` timestamp interval** (`ts - prevTs`, nearest-rank p95) **separately** from synchronous JS `drawExecMs`. |
| **Spatial hit-testing latency (p95)** | **≤ 16 ms** | ≤ 4 ms | **500 deterministic seeded queries** (`seed = 9001`) across `900 × 600 mm`; reports `mean`, `p95`, `max`, plus live pointer hover stats (reset per run). |
| **Main-thread blocking tasks during interaction** | **0 long tasks > 200 ms** | 0 long tasks > 50 ms | Scoped `PerformanceObserver({ entryTypes: ['longtask'] })` active strictly during each isolated benchmark run, flushed via `takeRecords()`. Unsupported browsers report `N/A` (never assumed `0`). |
| **Renderer memory (20k entities loaded)** | **≤ 250 MB RSS** | ≤ 150 MB RSS | **Never inferred from JS buffer bytes or Chrome `performance.memory`.** Must be measured on Windows (procedure below). |

## Reproducible Windows WebView2 Memory Measurement Procedure

1. Launch LaserCalc in WebView2 on the target Windows machine and open the **20,000-entity benchmark** (`seed = 2026`, all 6 layers visible).
2. Run **اجرای آزمون کامل ۱۲۰ فریم** once to warm up and populate all metrics.
3. Open **Windows Task Manager → Details**: locate the LaserCalc `msedgewebview2.exe` renderer child process and record **Memory (active private working set)** and **Commit size** (MB).
4. Optionally capture a **Heap snapshot** in WebView2 DevTools (`Memory` tab) for deeper leak tracking; archive alongside the exported JSON report.

## Required Metadata per Official Run

Every archived JSON run record (`lasercalc-adr004-20000-2026.json`) must include:
- `CPU`, `RAM`, `GPU`
- `Windows version` / build number
- `WebView2 Runtime version`
- `Display resolution & DPI scaling`
- `Run timestamp (UTC)`, `measurement method`, and `environmentType` (`browser_preview_non_official` vs. official Windows WebView2 record).

## Current Status

- Automated unit tests (`tests/frontend/test_benchmark.mjs`) verify fixture determinism, bed bounds, 6-layer distribution, buffer byte accounting, statistics math, and threshold invariants.
- **Official Windows WebView2 benchmark:** **NOT YET RUN** (requires minimum-baseline Windows hardware).
