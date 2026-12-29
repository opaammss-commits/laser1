export const config = {
  runner: 'local',
  specs: ['./tests/e2e/**/*.spec.mjs'],
  maxInstances: 1,
  capabilities: [{
    browserName: 'tauri',
    'tauri:options': {
      application: './apps/desktop/src-tauri/target/debug/lasercalc-desktop.exe',
    },
  }],
  services: [[
    '@wdio/tauri-service',
    {
      driverProvider: 'external',
      autoInstallTauriDriver: true,
      autoDownloadEdgeDriver: true,
    },
  ]],
  framework: 'mocha',
  reporters: ['spec'],
  mochaOpts: {
    timeout: 120000,
  },
  logLevel: 'info',
};
