# Phase 0 Task 3 — Storage Paths Audit Record

- **Baseline GitHub Commit Cited:** `245a9ce7308306bbba536ad4a59a58fe5b164879`
- **Audit Scope:** Repository-wide code inspection across Rust (`apps/desktop/src-tauri/`), TypeScript (`src/`), Python (`engine/`), Tauri/NSIS (`tauri.conf.json`), tests (`tests/`), and CI workflows (`.github/workflows/`).
- **Phase 0 Approval Status:** **NOT approved** (remaining Windows VM, offline WebView2, PDF benchmark, and ADR-004 hardware gates remain open).
- **Task 3 Status:** **PASS WITH WARNINGS** (audit complete, misleading UI/ADR statements corrected, automated consistency test added, remaining unimplemented features and unverified Windows guarantees explicitly documented).

## Storage Audit Summary

| Category | Actual Windows Path | Implementation Evidence | Persistence | Verification Status | Risks |
|---|---|---|---|---|---|
| **DataRoot resolution** | `%LOCALAPPDATA%\LaserCalc\` (fallback: `%USERPROFILE%\AppData\Local\LaserCalc\`); explicit `io::ErrorKind::NotFound` if unset/empty/relative | `config/mod.rs`: `resolve_data_root()`, `default_data_root()`, `resolve_data_root_with()` | Absolute, persistent, independent of install dir | Unit tests added in `config/mod.rs` + `sqlite_repository.rs` (`cargo test` not executed in this Linux container) | `bootstrap.json` custom `<DataRoot>` referenced in older ADR-003 draft is **NOT implemented**. |
| **SQLite database** | `%LOCALAPPDATA%\LaserCalc\db\lasercalc.sqlite3` | `config/mod.rs`: `DB_FILENAME`, `DataDirectories::db_path()`; `repository/sqlite.rs`: `SqliteLocalRepository` (Migration v1, `PRAGMA quick_check(1)`, WAL, `synchronous=FULL`, `close()`) | Absolute, persistent, independent of install dir | Implementation inspected; stdlib SQL sanity check passed locally; `cargo test --test sqlite_repository` pending CI on latest working tree | No backup/restore protection yet. NSIS upgrade/uninstall preservation unverified on Windows VM. |
| **Imported design & original input files** | `%LOCALAPPDATA%\LaserCalc\vault\` | `config/mod.rs`: `DataDirectories.vault_dir` (`create_dir_all` only) | Absolute, outside install dir | **Directory exists only — NOT implemented** | Zero import, filename sanitization, path-traversal guard, symlink/junction guard, or overwrite protection exists yet. |
| **Processed files & generated outputs (PDF/DXF)** | `%LOCALAPPDATA%\LaserCalc\exports\` | `config/mod.rs`: `DataDirectories.exports_dir` (`create_dir_all` only). *Frontend `BenchmarkCanvasView.tsx` uses browser Blob download `lasercalc-adr004-*.json`, not `exports/`.* | Absolute, outside install dir | **Directory exists only — NOT implemented** | No atomic write, collision/overwrite confirmation, or export path validation exists yet. |
| **Temporary files & cache** | `%LOCALAPPDATA%\LaserCalc\cache\` (no runtime code writes to `std::env::temp_dir()`; tests alone use `temp_dir()`) | `config/mod.rs`: `DataDirectories.cache_dir` (`create_dir_all` only) | Absolute, outside install dir | **Directory exists only — NOT implemented** | No temp-file helper, failure/cancel/shutdown cleanup, or orphan-file reaping exists yet. |
| **Logs** | `%LOCALAPPDATA%\LaserCalc\logs\lasercalc-desktop.log` (shutdown DB-close error only). Python logs to `stderr`, buffered in memory (128 lines × 8 KiB) in `sidecar/supervisor.rs`. | `src/lib.rs`: `log_shutdown_error()`, `write_shutdown_log_to()`; `engine/lasercalc_engine/__main__.py`: `logging.basicConfig(stream=sys.stderr)` | Absolute, outside install dir | **Partially implemented** (`cargo test --lib` unit test pending CI on latest working tree) | No general structured rotating file logger; repeated shutdown errors have no size cap/rotation. |
| **Backups** | `%LOCALAPPDATA%\LaserCalc\backups\` | `config/mod.rs`: `DataDirectories.backups_dir` (`create_dir_all` only) | Absolute, outside install dir | **Directory exists only — NOT implemented** | Zero backup creation, scheduling, retention, integrity validation, or restore exists. |
| **Installed binaries & Python sidecar** | `%LOCALAPPDATA%\Programs\LaserCalc\` and `<resource_dir>\binaries\lasercalc-engine\lasercalc-engine.exe` | `tauri.conf.json` (`installMode: "currentUser"`, `resources: ["binaries/lasercalc-engine/**/*"]`); `engine/build_sidecar.py` (`--onedir`); `sidecar/supervisor.rs`: `packaged_executable_path()` | Intended read-only, separate from `<DataRoot>` | Source config inspected; Windows VM zero-write & upgrade/uninstall tests **NOT executed** | No custom NSIS `installerHooks`; unverified VC++ DLL presence and runtime write isolation on clean Windows 10/11 VMs. |

## Backup and Restore Matrix (Audit Only — No Implementation Added)

| Capability | Status |
|---|---|
| Backup creation | **NOT IMPLEMENTED** |
| Automatic backup scheduling | **NOT IMPLEMENTED** |
| Manual backup | **NOT IMPLEMENTED** |
| Backup retention | **NOT IMPLEMENTED** |
| Backup integrity validation | **NOT IMPLEMENTED** |
| Restore functionality | **NOT IMPLEMENTED** |
| Restore validation | **NOT IMPLEMENTED** |
| Protection against overwriting newer user data | **NOT IMPLEMENTED** |

## Installer, Update & Uninstallation Verification Split

- **Verified by source inspection:** `tauri.conf.json` sets `targets: ["nsis"]`, `installMode: "currentUser"`, `webviewInstallMode: { "type": "offlineInstaller", "silent": true }`, `resources: ["binaries/lasercalc-engine/**/*"]`, and defines no custom `installerHooks` or uninstall scripts.
- **Verified by automated tests:** `tests/frontend/test_storage_paths.mjs` validates `DB_FILENAME`, UI/ADR alignment, absence of removed relative/temp fallbacks, and NSIS JSON settings.
- **Verified by actual Windows VM testing:** **NONE** (not executed in this environment).
- **Still unverified:** Zero runtime writes under `%LOCALAPPDATA%\Programs\LaserCalc\`, upgrade preservation of `<DataRoot>` and `lasercalc.sqlite3` SHA-256, uninstall prompt (`deleteAppData` behavior) and `<DataRoot>` survival, and clean offline non-admin Windows 10/11 WebView2 installation.

## Security & File Lifecycle Findings (Code-Evidenced Only)

1. **No path-confinement helper yet (High — prerequisite for Phase 1 file I/O):** `vault/`, `exports/`, and `cache/` have no canonicalized containment checks, filename sanitization, symlink/junction checks, or overwrite confirmation because no runtime code reads/writes them yet.
2. **Shutdown log has no size cap/rotation (Low):** `write_shutdown_log_to()` appends indefinitely to `lasercalc-desktop.log` only on `repository.close()` errors.
3. **Sidecar environment isolation (Informational, per ADR-005):** `sidecar/supervisor.rs` strips `DATABASE_URL`, `SQLITE_PATH`, `LASERCALC_DB_PATH`, `LASERCALC_DB_KEY`, and `LASERCALC_DATA_ROOT`, but Python still inherits the logged-in Windows user's OS token (not an AppContainer sandbox).
4. **No unintended deletion in runtime code:** `fs::remove_dir_all` appears only in unit/integration test cleanup (`TempDataRoot::drop`, `lib.rs::tests`), and `shutil.rmtree` appears only in build script `engine/build_sidecar.py` when refreshing the staged PyInstaller bundle.
