# ADR-004: Frontend 20,000-Entity Synthetic Canvas Performance Criteria

- **Status:** **PENDING — Not Passed.** Target criteria are approved; official acceptance requires measurement on the minimum-baseline Windows WebView2 hardware below. Browser-preview runs and unit tests are strictly **non-official**.

## Benchmark Scope Clarification

This ADR measures **only** frontend Canvas 2D rendering, pan/zoom interaction frame intervals, spatial-grid hit testing, and main-thread long tasks using a **deterministic synthetic 20,000-entity fixture** (`seed = 2026`).

- **In scope (ADR-004):** Typed-array upload/setup, Canvas 2D batch draw, 120-frame pan/zoom `rAF` intervals, 500-query hit testing, scoped long tasks, and WebView2 renderer RSS on Windows.
- **OUT of scope (requires separate Phase 1 benchmark ADR):** Real **DXF file parsing / import pipeline performance** (disk I/O, `ezdxf` parsing, curve flattening, topology repair, duplicate detection, and Rust ↔ Python IPC payload transfer).

## Reference Test Hardware

| Tier | CPU | RAM | GPU | Display | OS / Runtime |
|---|---|---|---|---|---|
| **Minimum Baseline (Acceptance Gate)** | 4-core x86_64 (e.g., Intel Core i5-8250U / AMD Ryzen 5 3500U class) | 8 GB | Integrated (Intel UHD 620 / Vega 8) | 1920×1080, 100–125% DPI | Windows 10/11 + WebView2 Evergreen |
| **Workshop Recommended** | 6-core x86_64 | 16 GB | Integrated or entry discrete | 1920×1080+ | Windows 11 + SSD |

## Deterministic Benchmark Fixture & Layer Enforcement

- **20,000 mixed 2D entities** (`seed = 2026`) inside a `900 × 600 mm` Ruida RD6332 bed envelope across **6 user-configurable layers**.
- **Official runs MUST enable all 6 layers.** If the user had hidden any layer before clicking Run, the benchmark temporarily forces all 6 layers visible for the entire measurement, records `allSixLayersEnabled` and `layersWereTemporarilyForced` in the JSON report, and restores the user's previous visibility mask afterward.
- Rendered via layered **HTML5 Canvas 2D** with a `30 × 20` spatial grid index (`Int32Array` buckets).

## Measurable Pass / Fail Targets & Strictly Isolated Phases

| Phase | Metric | Minimum Baseline (Pass/Fail) | Recommended Target | Exact Measurement Definition |
|---|---|---|---|---|
| **Phase A** | **Initial load + first presented frame** | **≤ 500 ms** | ≤ 200 ms | Starts before dataset generation; reports `datasetGenerationMs` and `firstDrawMs` separately; freezes `initialLoadToPresentedMs` on **double `requestAnimationFrame`** strictly **before** hit testing or stress frames execute. |
| **Phase B** | **Spatial hit-testing latency (p95)** | **≤ 16 ms** | ≤ 4 ms | **500 deterministic seeded queries** (`seed = 9001`) executed strictly **after** Phase A finishes; reports `mean`, `p95`, `max`, plus live hover stats (reset per run). |
| **Phase C** | **Pan / Zoom frame interval (p95)** | **≤ 33.3 ms (≥ 30 FPS)** | ≤ 16.7 ms (≥ 60 FPS) | **120 consecutive `requestAnimationFrame` callbacks**; reports actual `rAF` interval (`ts - prevTs`, nearest-rank p95) separately from synchronous JS `drawExecMs`. |
| **Phase C** | **Long tasks during 120-frame window** | **0 long tasks > 200 ms** | 0 long tasks > 50 ms | Scoped `PerformanceObserver({ entryTypes: ['longtask'] })` started **immediately before** Phase C and flushed/disconnected **immediately after** frame 120. Reports `supported=true` only when construction AND `observe()` succeed; otherwise reports **`N/A`** (never `0`, never passes threshold). |
| **Windows** | **Total renderer memory (20k entities loaded)** | **≤ 250 MB RSS** | ≤ 150 MB RSS | Sum of **all** LaserCalc WebView2 `--type=renderer` processes (see procedure below). Never inferred from JS buffer bytes or Chrome `performance.memory`. |

## Reproducible Windows Multi-Process WebView2 Memory Measurement

WebView2 uses a multi-process Chromium architecture. A single Tauri app may spawn a **browser process**, a **GPU process**, **utility/network processes**, and **one or more renderer processes**. Never measure only one renderer if multiple exist.

1. Launch `LaserCalc.exe` on the target Windows machine, open the **20,000-entity benchmark** (`seed = 2026`), and run **اجرای آزمون کامل ۱۲۰ فریم** once.
2. List **all** `msedgewebview2.exe` processes spawned for LaserCalc using PowerShell:
   ```powershell
   $parent = (Get-Process -Name "LaserCalc").Id
   Get-CimInstance Win32_Process -Filter "Name='msedgewebview2.exe'" |
     Select-Object ProcessId, ParentProcessId,
       @{N='PrivateMB';E={[math]::Round($_.WorkingSetSize / 1MB, 1)}},
       CommandLine |
     Format-List
   ```
   *(Or open **Task Manager → Details**, enable the **Command line** column, and inspect **Memory (active private working set)** for each `msedgewebview2.exe` associated with LaserCalc's `--user-data-dir`.)*
3. **Classify by process flag:**
   - **Renderer total (acceptance metric ≤ 250 MB):** Sum the active private working set across **every** LaserCalc `--type=renderer` process.
   - **Record separately (informational):** Browser process (no `--type=`), `--type=gpu-process`, and `--type=utility` processes.
4. Optionally capture a **Heap snapshot** in WebView2 DevTools (`Memory` tab) for each active renderer when investigating leaks. Archive alongside the exported JSON report.

## Required Metadata per Official Run

Every archived JSON run record (`lasercalc-adr004-20000-2026.json`) must include: `CPU`, `RAM`, `GPU`, `Windows version` / build, `WebView2 version`, `Display resolution & DPI`, `layersVisibleDuringRun`, `allSixLayersEnabled`, `layersWereTemporarilyForced`, `benchmarkScope`, `environmentType`, and recorded renderer/browser/GPU memory breakdown.

## Current Status

- Automated unit & regression tests (`tests/frontend/test_benchmark.mjs`) verify phase-timing isolation, long-task observer lifecycle/failure handling, 6-layer official mask enforcement, fixture determinism, buffer bytes, and statistics math.
- **Official Windows WebView2 benchmark:** **PENDING — NOT YET RUN** (requires minimum-baseline Windows hardware).
