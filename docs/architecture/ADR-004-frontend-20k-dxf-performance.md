# ADR-004: Frontend 20,000-Entity DXF Performance Acceptance Criteria

- **Status:** Approved Target Criteria (Browser baseline testable now; WebView2 baseline pending Windows)

## Reference Test Hardware

| Tier | CPU | RAM | GPU | Display | OS / Runtime |
|---|---|---|---|---|---|
| **Minimum Baseline (Acceptance Gate)** | 4-core x86_64 (e.g., Intel Core i5-8250U / AMD Ryzen 5 3500U class) | 8 GB | Integrated (Intel UHD 620 / Vega 8) | 1920×1080, 100–125% DPI | Windows 10/11 + WebView2 Evergreen |
| **Workshop Recommended** | 6-core x86_64 | 16 GB | Integrated or entry discrete | 1920×1080+ | Windows 11 + SSD |

## Deterministic Benchmark Fixture

- **20,000 mixed 2D entities** inside a `900 × 600 mm` Ruida RD6332 bed envelope across **6 user-configurable layers**:
  - Lines, rectangles/closed polylines, circles, and circular arcs (seeded PRNG for reproducible comparisons).
- Rendered via layered **HTML5 Canvas 2D** (never 20,000 SVG DOM nodes) with a simple grid/spatial bucket index for hit-testing and screen-space culling.

## Measurable Pass / Fail Targets

| Metric | Minimum Baseline (Pass/Fail) | Recommended Target | Measurement Method |
|---|---|---|---|
| **Initial load + first complete frame** (from in-memory typed array / parsed payload) | **≤ 500 ms** | ≤ 200 ms | `performance.now()` delta before upload to end of first `requestAnimationFrame` paint |
| **Pan / Zoom steady-state frame time (p95)** | **≤ 33.3 ms (≥ 30 FPS)** | ≤ 16.7 ms (≥ 60 FPS) | Automated pan/zoom script sampling 120 consecutive frames |
| **Single click / hover hit-test** | **≤ 16 ms** | ≤ 4 ms | `performance.now()` delta per spatial query |
| **Main-thread blocking tasks during interaction** | **0 long tasks > 200 ms** | 0 long tasks > 50 ms | PerformanceObserver (`longtask`) |
| **Renderer memory (20k entities loaded)** | **≤ 250 MB RSS** | ≤ 150 MB RSS | Windows Task Manager / WebView2 DevTools Memory snapshot |

## Note on Current Preview

The Phase 0 UI shell includes an interactive **20,000-Entity Canvas Benchmark** using the exact seeded generator spec above so initial timings can be observed immediately in any browser, and re-run verbatim inside WebView2 on the target Windows hardware.
