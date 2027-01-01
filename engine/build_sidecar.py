"""Build script for packaging lasercalc_engine as a PyInstaller --onedir Windows sidecar.

NOTE: Must run on a Windows x86_64 host/runner (e.g. GitHub Actions windows-latest).
We intentionally use --onedir instead of --onefile for fast startup and fewer
Windows Defender false positives.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENTRY = ROOT / "lasercalc_engine" / "__main__.py"
DIST_OUT = ROOT / "dist" / "lasercalc-engine"
TAURI_BIN_DIR = ROOT.parent / "apps" / "desktop" / "src-tauri" / "binaries"


def main() -> int:
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        "lasercalc-engine",
        "--paths",
        str(ROOT),
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build"),
        str(ENTRY),
    ]
    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=str(ROOT))

    if TAURI_BIN_DIR.exists():
        target = TAURI_BIN_DIR / "lasercalc-engine"
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(DIST_OUT, target)
        print(f"Copied sidecar bundle to {target}")

        # Sparrow is a separately compiled native optimizer executable. Keep it
        # beside the Python sidecar so the bundled bridge can resolve it offline.
        sparrow_name = "sparrow.exe" if sys.platform == "win32" else "sparrow"
        sparrow_source = ROOT / ".tools" / "sparrow" / "bin" / sparrow_name
        if not sparrow_source.is_file():
            raise FileNotFoundError(
                f"Pinned Sparrow optimizer binary is missing: {sparrow_source}. "
                "Build it before packaging the desktop sidecar."
            )
        sparrow_target = target / sparrow_name
        shutil.copy2(sparrow_source, sparrow_target)
        if sparrow_target.stat().st_size <= 0:
            raise RuntimeError("Bundled Sparrow optimizer binary is empty")
        print(f"Bundled Sparrow optimizer: {sparrow_target} ({sparrow_target.stat().st_size} bytes)")

        license_sources = (
            ROOT / "licenses" / "Sparrow-MIT.txt",
            ROOT / "licenses" / "Jagua-rs-MPL-2.0.txt",
            ROOT / "licenses" / "THIRD_PARTY_NOTICES.md",
            ROOT / "licenses" / "jagua-rs-v1.0.0-source.zip",
            ROOT / "licenses" / "RUST_DEPENDENCIES.json",
            ROOT / "licenses" / "rust-vendor-source.zip",
        )
        missing_licenses = [str(path) for path in license_sources if not path.is_file()]
        if missing_licenses:
            raise FileNotFoundError(
                "Required V6 third-party license/source materials are missing: "
                + ", ".join(missing_licenses)
            )
        license_target = target / "licenses"
        license_target.mkdir(parents=True, exist_ok=True)
        for source in license_sources:
            shutil.copy2(source, license_target / source.name)
        print(f"Bundled Sparrow/jagua-rs license and source notices in {license_target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
