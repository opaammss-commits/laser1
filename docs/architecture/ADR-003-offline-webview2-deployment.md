# ADR-003: Genuinely Offline WebView2 & Non-Admin Windows Installation Strategy

- **Status:** Drafted — Clean Offline Windows 10 Standard-User Verification PENDING

## Objective

Install and run LaserCalc on clean **Windows 10** and **Windows 11** machines **without internet access** and **without administrator privileges** wherever Windows allows.

## Packaging Configuration

- Tauri v2 NSIS bundler configured in `apps/desktop/src-tauri/tauri.conf.json`:
  - `installMode: "currentUser"` → installs binaries strictly under `%LOCALAPPDATA%\Programs\LaserCalc\`.
  - `webviewInstallMode: { "type": "offlineInstaller" }` → embeds Microsoft's Evergreen Standalone Installer (`MicrosoftEdgeWebView2RuntimeInstallerX64.exe`) inside the NSIS installer (zero runtime download).
- Mutable user data lives **strictly outside** the install directory under `%LOCALAPPDATA%\LaserCalc\` (or a user-selected custom `<DataRoot>` configured via `%LOCALAPPDATA%\LaserCalc\config\bootstrap.json`).

## Non-Admin Installation Reality & Documented Elevation Scenarios

Per Microsoft's WebView2 deployment behavior and Windows security rules, **do not claim universal zero-elevation installs until verified on real target VMs**:

| Scenario | Expected Privilege | Notes / Mitigation |
|---|---|---|
| Clean Windows 11 (WebView2 already present) | **Standard user (no UAC)** | NSIS skips WebView2 installer; installs LaserCalc per-user into `%LOCALAPPDATA%\Programs\LaserCalc\`. |
| Clean Windows 10, no internet, **no WebView2**, normal policy | **Standard user (expected)** — *MUST BE VERIFIED* | Evergreen Standalone Installer installs per-user under `%LOCALAPPDATA%\Microsoft\EdgeWebView\Application\`. **Test required** on unpatched/offline Win10 VM to confirm zero UAC prompt. |
| Corrupted prior per-machine WebView2 in `Program Files (x86)` | **Administrator required** | Repairing or overwriting machine-wide WebView2 triggers UAC. Documented for shop IT/admin. |
| Enterprise GPO / AppLocker / WDAC blocking `%LOCALAPPDATA%` installers | **Administrator required** | Admin must pre-install WebView2 Evergreen machine-wide or whitelist LaserCalc installer. |
| Guaranteed zero-elevation fallback (if Win10 VM test fails with UAC) | **Standard user (no UAC)** | Ship optional **Fixed Version WebView2 Runtime** extracted strictly inside `%LOCALAPPDATA%\Programs\LaserCalc\webview2\` (+~160–200 MB unpacked; app updates carry runtime security patches). |

## VC++ Runtime Dependencies

Bundled Python `--onedir` binaries (NumPy, OpenCV headless, Shapely) depend on Microsoft Visual C++ Runtime DLLs (`vcruntime140.dll`, `msvcp140.dll`, `vcruntime140_1.dll`). PyInstaller's build must verify those DLLs are collected inside the `--onedir` bundle (or ship an explicit notice if absent) so clean Windows 10 images do not fail with missing DLL dialogs.

## Mandatory Verification Protocol (Pending Windows VMs)

1. Prepare **Windows 10 VM snapshot** with WebView2 removed and a **standard (non-Administrator)** user account.
2. Prepare **Windows 11 VM snapshot** with a **standard (non-Administrator)** user account.
3. **Disconnect virtual NIC completely** before copying/running the installer.
4. Copy installer `.exe` via local ISO/media and run as standard user.
5. Record whether **any UAC prompt**, internet attempt, or missing-DLL error occurs.
6. Confirm LaserCalc launches, renders Persian RTL with bundled Vazirmatn/JetBrains Mono fonts, starts/stops Python sidecar cleanly, and writes **zero files** inside `%LOCALAPPDATA%\Programs\LaserCalc\`.
7. Test upgrade (preserving `<DataRoot>`) and uninstall (removing binaries, preserving `<DataRoot>`).
