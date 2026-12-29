# Dependency security review — Windows release

Date: 2026-12-29
Reviewed branch: `qa/security-release-hardening-clean`
Reviewed commit: `45460ed0cf430ccce796138ceb3712d86e47c265`
CI run: [52592344188](https://github.com/opaammss-commits/laser1/actions/runs/52592344188)

## Result

The Windows-focused security gate passed in CI:

- npm audit: no known vulnerabilities.
- pip-audit: no known vulnerabilities.
- Rust dependency audit: completed successfully with six non-fatal advisories.
- Windows Rust/SQLite tests, Windows WebView2 E2E, frontend/Python checks: passed.
- The bundled SQLite dependency is `libsqlite3-sys 0.39.1`, which is the patched line for the previously identified SQLite advisory.

## Rust advisories retained in the cross-platform lock graph

The audit reports five unmaintained-crate notices:

- `chrono` — RUSTSEC-2026-0543
- `proc-macro-error` — RUSTSEC-2024-0370
- `zbus_names` — RUSTSEC-2026-0371
- `zvariant` — RUSTSEC-2026-0370
- `zvariant_derive` — RUSTSEC-2026-0372

It also reports the unsoundness advisory RUSTSEC-2024-0429 for `glib 0.18.5`.

The generated dependency tree shows that GLib enters through the GTK/WebKitGTK/Linux Tauri backend dependency graph. These packages are not part of the Windows WebView2 runtime or Windows installer payload. The current release gate is specifically for Windows. This is a platform-scoped assessment, not a claim that the full cross-platform dependency graph is advisory-free.

## Release decision and limitations

- Windows release security gate: **passed with documented platform-scoped dependency notices**.
- Do not suppress or globally ignore these RustSec advisories.
- Do not claim Linux/macOS security clearance. Reassess and remediate the GTK/WebKitGTK dependency chain before supporting those targets.
- Reassess all unmaintained notices when upgrading Tauri or its transitive dependencies.
- This review does not replace clean-machine installation and runtime acceptance on supported Windows 10/11 systems.

## Evidence

The diagnostic step `cargo tree --locked -i glib` in CI run 52592344188 confirms the GTK/WebKitGTK dependency path. The same run uploaded the generated `Cargo.lock` as artifact `lasercalc-generated-cargo-lock` (artifact ID 18173414674) for the reproducible-lockfile workstream.
