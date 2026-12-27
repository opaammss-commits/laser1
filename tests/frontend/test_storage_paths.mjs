/**
 * Focused consistency checks ensuring UI storage paths, ADR-003 documentation,
 * Rust config constants, and Tauri NSIS configuration stay aligned without
 * stale filenames or unverified guarantees.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');

const configRs = fs.readFileSync(
  path.join(ROOT, 'apps/desktop/src-tauri/src/config/mod.rs'),
  'utf8',
);
const settingsTsx = fs.readFileSync(path.join(ROOT, 'src/components/SettingsView.tsx'), 'utf8');
const adr003 = fs.readFileSync(
  path.join(ROOT, 'docs/architecture/ADR-003-offline-webview2-deployment.md'),
  'utf8',
);
const tauriConf = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'apps/desktop/src-tauri/tauri.conf.json'), 'utf8'),
);

// 1. Verify Rust DB_FILENAME constant and absence of silent relative/temp fallbacks
const dbMatch = configRs.match(/pub const DB_FILENAME: &str = "([^"]+)";/);
assert.ok(dbMatch, 'Expected DB_FILENAME constant in config/mod.rs');
const dbFilename = dbMatch[1];
assert.equal(dbFilename, 'lasercalc.sqlite3', 'Unexpected DB_FILENAME in config/mod.rs');
assert.ok(
  !/PathBuf::from\("LaserCalcData"\)/.test(configRs),
  'config/mod.rs must not fall back to relative LaserCalcData path',
);
assert.ok(
  !/std::env::temp_dir/.test(configRs),
  'config/mod.rs must not fall back to temp_dir',
);

// 2. Verify SettingsView matches exact DB filename, lists all DataDirectories, and omits unverified claims
assert.ok(
  settingsTsx.includes(`%LOCALAPPDATA%\\\\LaserCalc\\\\db\\\\${dbFilename}`),
  `SettingsView.tsx must display exact DB filename ${dbFilename}`,
);
assert.ok(
  !settingsTsx.includes('lasercalc.db'),
  'SettingsView.tsx must not display stale filename lasercalc.db',
);
for (const dirName of ['db', 'vault', 'exports', 'cache', 'logs', 'backups']) {
  assert.ok(
    settingsTsx.includes(`%LOCALAPPDATA%\\\\LaserCalc\\\\${dirName}\\\\`),
    `SettingsView.tsx must list DataDirectories subdirectory: ${dirName}`,
  );
}
assert.ok(
  settingsTsx.includes('%LOCALAPPDATA%\\\\Programs\\\\LaserCalc\\\\'),
  'SettingsView.tsx must list Windows currentUser install directory',
);
assert.ok(
  !settingsTsx.includes('پشتیبان‌های خودکار'),
  'SettingsView.tsx must not claim automatic backups are implemented',
);
assert.ok(
  !settingsTsx.includes('هرگز پایگاه داده'),
  'SettingsView.tsx must not guarantee uninstall preservation before Windows VM verification',
);

// 3. Verify ADR-003 matches actual implementation and documents unimplemented features honestly
assert.ok(
  adr003.includes(`%LOCALAPPDATA%\\LaserCalc\\db\\${dbFilename}`),
  `ADR-003 must document exact DB filename ${dbFilename}`,
);
assert.ok(
  !adr003.includes('lasercalc.db'),
  'ADR-003 must not reference stale filename lasercalc.db',
);
assert.ok(
  adr003.includes('bootstrap.json') && adr003.includes('NOT IMPLEMENTED'),
  'ADR-003 must explicitly mark bootstrap.json custom DataRoot as NOT IMPLEMENTED',
);
assert.ok(
  adr003.includes('NOT yet verified'),
  'ADR-003 must explicitly state upgrade/uninstall data preservation is NOT yet verified',
);

// 4. Verify Tauri NSIS packaging configuration matches documented expectations
assert.deepEqual(tauriConf.bundle?.targets, ['nsis']);
assert.equal(tauriConf.bundle?.windows?.nsis?.installMode, 'currentUser');
assert.equal(tauriConf.bundle?.windows?.webviewInstallMode?.type, 'offlineInstaller');
assert.equal(tauriConf.bundle?.windows?.webviewInstallMode?.silent, true);
assert.deepEqual(tauriConf.bundle?.resources, ['binaries/lasercalc-engine/**/*']);
assert.equal(
  tauriConf.bundle?.windows?.nsis?.installerHooks,
  undefined,
  'No custom NSIS installerHooks should be silently assumed; update audit if added',
);

console.log(
  `Storage path consistency tests passed: DB_FILENAME=${dbFilename}, all 6 DataDirectories + install dir + ADR-003 + NSIS config aligned.`,
);
