import assert from 'node:assert/strict';
import path from 'node:path';

const byTestId = (id) => `[data-testid="${id}"]`;
let pickDxfMock;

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
  await pickDxfMock.mockResolvedValue(fixturePath);
  await $(byTestId('choose-dxf-button')).click();

  await browser.waitUntil(async () => {
    await pickDxfMock.update();
    const calls = pickDxfMock.mock?.calls ?? [];
    const bodyText = await $('body').getText();
    return calls.length > 0 && (
      bodyText.includes(fixtureName)
      || bodyText.includes('خطا')
      || bodyText.includes('Error')
    );
  }, {
    timeout: 30000,
    timeoutMsg: `pick_dxf_file mock was not invoked or ${fixtureName} produced no UI result`,
  });

  const bodyText = await $('body').getText();
  if (!bodyText.includes(fixtureName)) {
    throw new Error(`DXF picker was invoked but analysis did not load ${fixtureName}. UI: ${bodyText.slice(-1200)}`);
  }

  const layerOperation = await $('select[aria-label="نوع عملیات لایه CUT_RED"]');
  await layerOperation.waitForDisplayed();
  await layerOperation.selectByAttribute('value', 'cut');
  await $('//button[contains(normalize-space(.), "اعمال نگاشت و محاسبه عملیات")]').click();
  await $(byTestId('machine-profile-select')).waitForDisplayed();
};

describe('LaserCalc Windows WebView2 profile workflow', () => {
  it('creates profiles, applies them, and preserves their values when another DXF is loaded', async () => {
    // Ensure the frontend invoke interceptor is fully installed before registering mocks.
    await browser.tauri.execute(async () => {
      await window.wdioTauri.waitForInit();
      return true;
    });
    pickDxfMock = await browser.tauri.mock('pick_dxf_file');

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
    const findOption = async (select, name) => {
      const options = await select.$$('option');
      const rows = await Promise.all(options.map(async (option) => ({
        value: await option.getAttribute('value'),
        text: await option.getText(),
      })));
      return rows.find((row) => row.text.includes(name));
    };
    const machineOption = await findOption(machine, 'E2E CO2 Machine');
    const materialOption = await findOption(material, 'E2E MDF 3mm');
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
