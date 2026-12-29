# Phase 0 Acceptance Checklist (Honest Verification Status)

> **Rule:** Phase 1 MUST NOT begin until every required Phase 0 criterion is verified and marked **PASS**.

| ID | Criterion | Verification Environment | Status | Notes |
|---|---|---|---|---|
| P0-1 | Repository initialized with clean modular layout & small commits | Linux container | **PASS** | Git history initialized on `main` with scoped commits. |
| P0-2 | ADR-001 (integer Rial `i64`, exact Toman conversion, zero float math) documented | Linux container | **PASS** | `docs/architecture/ADR-001-monetary-storage-and-currency.md` |
| P0-3 | Contracts (`packages/contracts`) generate matching TS / Python / Rust & pass round-trip/negative tests | Linux container | **PASS** | Verified via `node tests/contracts/test_contracts.mjs`. |
| P0-4 | Python sidecar framed stdio JSON-RPC 2.0 (ping, `financial_math_enabled: false`, progress, cancel, clean stderr) | Linux container | **PASS** | Verified via `python3 -m unittest tests/engine/test_rpc.py -v`. |
| P0-5 | Frontend formatter tests (Persian UI digits, Latin engineering digits, Jalali/Gregorian, BigInt Toman/Rial rounding) | Linux container | **PASS** | Verified via `node --experimental-strip-types tests/frontend/test_formatters_and_money.mjs`. |
| P0-6 | React RTL dark/light UI shell with offline bundled Vazirmatn & JetBrains Mono builds cleanly (`tsc` + `vite build`) | Linux container | **PASS** | Verified via `tsc --noEmit` and `vite build`. |
| P0-7 | Rust `cargo test --lib` (authoritative integer Rial module + framing + Job Object compile check) | `windows-latest` CI | **PASS** | Verified in successful run [52278200340](https://github.com/opaammss-commits/laser1/actions/runs/52278200340). |
| P0-8 | PyInstaller `--onedir` build + zero orphan processes on close (Windows Job Object) | `windows-latest` CI / Win10-11 | **PARTIAL** | Sidecar build, PE validation, Rust↔Python subprocess integration passed in run 52278200340; explicit close/kill orphan-process acceptance remains unverified. |
| P0-9 | Offline WebView2 NSIS install on **clean Windows 10 VM (no internet, standard non-admin user)** & Windows 11 VM | Clean offline Windows VMs | **PENDING (env blocked)** | Verify zero UAC prompts (or document elevation/Fixed Version fallback per ADR-003). |
| P0-10 | Confirm zero runtime writes under `%LOCALAPPDATA%\Programs\LaserCalc\` | Clean Windows VM | **PENDING (env blocked)** | Checked during P0-9 run. |
| P0-11 | Persian PDF benchmark (Typst vs WebView2) with mixed Farsi/English, numerals, tables, vector nesting & clipboard order | Windows 10/11 | **PENDING (env blocked)** | Templates ready in `tests/pdf_benchmark/`; record winner in ADR-002. |
| P0-12 | 20,000-entity DXF Canvas performance check (ADR-004 targets on minimum baseline hardware) | Target Win10/11 WebView2 | **PENDING (WebView2)** | Interactive benchmark implemented in Phase 0 UI shell for live testing. |


## DXF Analysis Milestone (Phase 1 foundation — current branch)

**Branch:** `feature/dxf-import-foundation`  
**PR:** [#3](https://github.com/opaammss-commits/laser1/pull/3) (Draft; not merged)  
**Verified commit:** `b77aeeb54def25102c694ccd6fe6a85d33b57a83`  
**CI:** [Run 52278200340](https://github.com/opaammss-commits/laser1/actions/runs/52278200340) — all jobs successful on Linux and Windows.

### Implemented and CI-verified
- [x] DXF metadata, version, units, layers, extents and entity inventory.
- [x] Read-only geometry normalization and supported entity path-length measurement.
- [x] INSERT/MINSERT block expansion and supported transforms.
- [x] Explicit layer-to-operation mapping; unmapped layers stay unassigned.
- [x] Vector time estimation with speed, acceleration, passes, pierce/start delays and calibration.
- [x] Raster scan-time estimation as a separate model (not pixel decoding/dithering).
- [x] Per-operation vector calibration multipliers, combined with the global factor.
- [x] Python RPC, Rust/Tauri bridge, DXF picker and Persian analysis workspace.
- [x] Linux and Windows tests, frontend build, Windows sidecar packaging and Rust/SQLite/subprocess tests.
- [x] Automatic nesting explicitly excluded by accepted ADR-006.

### Still required before calling this milestone production-ready
- [ ] Validate path lengths against a larger set of real DXF files from different CAD tools.
- [ ] Add/verify difficult geometry cases and explicit approximation-error bounds for curves/transforms.
- [ ] Validate estimates against measured jobs on the user's CO2/Ruida RD6332 machine; do not claim controller parity yet.
- [ ] Implement persistent machine/material profiles and settings in SQLite.
- [ ] Complete raster image/pixel processing only if it remains in the approved product scope; current raster module estimates scan time from dimensions/DPI only.
- [ ] Run interactive GUI smoke tests on Windows 10/11 and the ADR-004 20,000-entity performance test.
- [ ] Complete clean offline Windows installation and runtime-write checks.
- [ ] Complete the Persian PDF benchmark and record the selected engine in ADR-002.

**Important:** CI success verifies automated tests/builds, not real-machine timing accuracy, clean-VM installation, or full GUI acceptance.
