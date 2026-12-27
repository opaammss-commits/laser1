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
| P0-7 | Rust `cargo test --lib` (authoritative integer Rial module + framing + Job Object compile check) | `windows-latest` CI / local Rust | **PENDING (env blocked)** | `cargo`/`rustc` not installed in current Linux container. |
| P0-8 | PyInstaller `--onedir` build + zero orphan processes on close (Windows Job Object) | `windows-latest` CI / Win10-11 | **PENDING (env blocked)** | Must execute on Windows host/runner. |
| P0-9 | Offline WebView2 NSIS install on **clean Windows 10 VM (no internet, standard non-admin user)** & Windows 11 VM | Clean offline Windows VMs | **PENDING (env blocked)** | Verify zero UAC prompts (or document elevation/Fixed Version fallback per ADR-003). |
| P0-10 | Confirm zero runtime writes under `%LOCALAPPDATA%\Programs\LaserCalc\` | Clean Windows VM | **PENDING (env blocked)** | Checked during P0-9 run. |
| P0-11 | Persian PDF benchmark (Typst vs WebView2) with mixed Farsi/English, numerals, tables, vector nesting & clipboard order | Windows 10/11 | **PENDING (env blocked)** | Templates ready in `tests/pdf_benchmark/`; record winner in ADR-002. |
| P0-12 | 20,000-entity DXF Canvas performance check (ADR-004 targets on minimum baseline hardware) | Target Win10/11 WebView2 | **PENDING (WebView2)** | Interactive benchmark implemented in Phase 0 UI shell for live testing. |
