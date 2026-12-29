import assert from 'node:assert/strict';
import path from 'node:path';

const byTestId = (id) => `[data-testid="${id}"]`;

const saveProfileAndAssert = async () => {
  await $(byTestId('profile-save')).click();
  await browser.waitUntil(async () => (
    await $('[role="status"]').isDisplayed()
    || await $('[role="alert"]').isDisplayed()
  ), {
    timeout: 15000,
    timeoutMsg: 'Profile save produced neither a success status nor an error alert',
  });

  const alert = await $('[role="alert"]');
  if (await alert.isDisplayed()) {
    throw new Error(`Profile save failed: ${await alert.getText()}`);
  }
  assert.equal(await $('[role="status"]').getText(), 'پروفایل ذخیره شد.');
};

const loadAndMapFixture = async (fixtureName) => {
  const fixturePath = path.resolve(`tests/e2e/fixtures/${fixtureName}`);
  await browser.execute((path) => {
    window.__LASERCALC_E2E__ = { consumeDxfPath: () => path };
  }, fixturePath);
  await $(byTestId('choose-dxf-button')).click();

  await browser.waitUntil(async () => {
    const bodyText = await $('body').getText();
    return bodyText.includes(fixtureName)
      || bodyText.includes('خطا')
      || bodyText.includes('Error');
  }, {
    timeout: 30000,
    timeoutMsg: `pick_dxf_file mock was not invoked or ${fixtureName} produced no UI result`,
  });

  const bodyText = await $('body').getText();
  if (!bodyText.includes(fixtureName)) {
    throw new Error(`DXF picker was invoked but analysis did not load ${fixtureName}. UI: ${bodyText.slice(-1200)}`);
  }

  // Loading a drawing must render the real geometry returned by the Python sidecar.
  const previewSvg = $(byTestId('dxf-preview-svg'));
  await previewSvg.waitForDisplayed({ timeout: 30000 });
  await browser.waitUntil(async () => {
    const paths = await previewSvg.$$('polyline, polygon');
    return paths.length >= 4;
  }, {
    timeout: 15000,
    interval: 250,
    timeoutMsg: `DXF preview did not render the four rectangle paths for ${fixtureName}`,
  });
  const previewPaths = await previewSvg.$$('polyline, polygon');
  const previewPathCount = previewPaths.length;
  assert.equal(previewPathCount, 4, 'preview should render all four fixture edges');

  const layerOperation = await $('select[aria-label="نوع عملیات لایه CUT_RED"]');
  await layerOperation.waitForDisplayed();
  await layerOperation.selectByAttribute('value', 'cut');
  await $('//button[contains(normalize-space(.), "اعمال نگاشت و محاسبه عملیات")]').click();
  await $(byTestId('machine-profile-select')).waitForDisplayed();
};

describe('LaserCalc Windows WebView2 profile workflow', () => {
  it('creates profiles, applies them, and preserves their values when another DXF is loaded', async () => {
    // The app intentionally starts on the overview tab; enter profile management first.
    await $(byTestId('nav-profiles-tab')).waitForDisplayed();
    await $(byTestId('nav-profiles-tab')).click();
    await $(byTestId('profile-category-machine')).waitForDisplayed();
    await $(byTestId('profile-category-machine')).click();
    await $(byTestId('profile-name')).setValue('E2E CO2 Machine');
    await $(byTestId('profile-payload')).setValue(JSON.stringify({
      acceleration_mm_per_s2: 1250,
      path_start_overhead_seconds: 0.4,
      calibration_factor: 1.1,
      operation_calibration_factors: { cut: 1.2 },
    }));
    await saveProfileAndAssert();

    await $(byTestId('profile-category-material')).click();
    await $(byTestId('profile-name')).setValue('E2E MDF 3mm');
    await $(byTestId('profile-payload')).setValue(JSON.stringify({
      operation_speeds_mm_s: { cut: 22, vector_engrave: 300, score: 80 },
      pass_counts: { cut: 2, vector_engrave: 1, score: 1 },
      pierce_delay_seconds: { cut: 0.15 },
    }));
    await saveProfileAndAssert();

    await $(byTestId('nav-dxf-tab')).click();
    await loadAndMapFixture('profile-smoke.dxf');

    const machine = $(byTestId('machine-profile-select'));
    const material = $(byTestId('material-profile-select'));
    const findOption = async (testId, name) => {
      // Read native <option> data in one browser-side operation. WDIO's
      // element collection is not a plain JS array in this Tauri driver.
      const rows = await browser.execute((id) => {
        const selectElement = document.querySelector(`[data-testid="${id}"]`);
        if (!(selectElement instanceof HTMLSelectElement)) return [];
        return Array.from(selectElement.options, (option) => ({
          value: option.value,
          text: option.textContent ?? '',
        }));
      }, testId);
      return rows.find((row) => row.text.includes(name));
    };
    const machineOption = await findOption('machine-profile-select', 'E2E CO2 Machine');
    const materialOption = await findOption('material-profile-select', 'E2E MDF 3mm');
    assert.ok(machineOption?.value, 'machine profile should be loaded from SQLite');
    assert.ok(materialOption?.value, 'material profile should be loaded from SQLite');

    await machine.selectByAttribute('value', machineOption.value);
    await material.selectByAttribute('value', materialOption.value);
    assert.equal(await $(byTestId('machine-acceleration')).getValue(), '1250');
    assert.equal(await $(byTestId('machine-path-overhead')).getValue(), '0.4');
    assert.equal(await $(byTestId('machine-calibration')).getValue(), '1.1');
    assert.equal(await $(byTestId('operation-speed-cut')).getValue(), '22');
    assert.equal(await $(byTestId('operation-passes-cut')).getValue(), '2');
    assert.equal(await $(byTestId('operation-calibration-cut')).getValue(), '1.2');
    assert.equal(await $(byTestId('operation-pierce-delay-cut')).getValue(), '0.15');

    await machine.selectByAttribute('value', '');
    assert.equal(await $(byTestId('machine-acceleration')).getValue(), '');
    await machine.selectByAttribute('value', machineOption.value);

    await loadAndMapFixture('profile-smoke-second.dxf');
    assert.equal(await machine.getValue(), machineOption.value, 'machine selection should survive DXF reload');
    assert.equal(await material.getValue(), materialOption.value, 'material selection should survive DXF reload');
    assert.equal(await $(byTestId('machine-acceleration')).getValue(), '1250');
    assert.equal(await $(byTestId('machine-path-overhead')).getValue(), '0.4');
    assert.equal(await $(byTestId('machine-calibration')).getValue(), '1.1');
    assert.equal(await $(byTestId('operation-speed-cut')).getValue(), '22');
    assert.equal(await $(byTestId('operation-passes-cut')).getValue(), '2');
    assert.equal(await $(byTestId('operation-calibration-cut')).getValue(), '1.2');
    assert.equal(await $(byTestId('operation-pierce-delay-cut')).getValue(), '0.15');
  });
});
