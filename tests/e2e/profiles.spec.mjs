import assert from 'node:assert/strict';
import path from 'node:path';

const byTestId = (id) => `[data-testid="${id}"]`;

describe('LaserCalc Windows WebView2 profile workflow', () => {
  it('creates persistent machine and material profiles and applies them in DXF estimation', async () => {
    await $(byTestId('profile-category-machine')).waitForDisplayed();
    await $(byTestId('profile-category-machine')).click();

    await $(byTestId('profile-name')).setValue('E2E CO2 Machine');
    await $(byTestId('profile-payload')).setValue(JSON.stringify({
      acceleration_mm_per_s2: 1250,
      path_start_overhead_seconds: 0.4,
      calibration_factor: 1.1,
      operation_calibration_factors: { cut: 1.2 }
    }));
    await $(byTestId('profile-save')).click();
    await $('[role="status"]').waitForDisplayed();

    await $(byTestId('profile-category-material')).click();
    await $(byTestId('profile-name')).setValue('E2E MDF 3mm');
    await $(byTestId('profile-payload')).setValue(JSON.stringify({
      operation_speeds_mm_s: { cut: 22, vector_engrave: 300, score: 80 },
      pass_counts: { cut: 2, vector_engrave: 1, score: 1 },
      pierce_delay_seconds: { cut: 0.15 }
    }));
    await $(byTestId('profile-save')).click();
    await $('[role="status"]').waitForDisplayed();

    await $('//button[contains(normalize-space(.), "تحلیل فایل DXF")]').click();
    const fixturePath = path.resolve('tests/e2e/fixtures/profile-smoke.dxf');
    await browser.execute((selectedPath) => {
      const core = window.__TAURI__?.core;
      if (!core?.invoke) throw new Error('Tauri invoke API is unavailable');
      const originalInvoke = core.invoke.bind(core);
      window.__LASERCALC_E2E_DXF_PATH = selectedPath;
      core.invoke = (command, args) => command === 'pick_dxf_file'
        ? Promise.resolve(window.__LASERCALC_E2E_DXF_PATH)
        : originalInvoke(command, args);
    }, fixturePath);
    await $(byTestId('choose-dxf-button')).click();
    await browser.waitUntil(async () => (await $('body').getText()).includes('profile-smoke.dxf'), { timeout: 30000, timeoutMsg: 'First DXF was not loaded into the analysis view' });
    const layerOperation = await $('select[aria-label="نوع عملیات لایه CUT_RED"]');
    await layerOperation.waitForDisplayed();
    await layerOperation.selectByAttribute('value', 'cut');
    await $('//button[contains(normalize-space(.), "اعمال نگاشت و محاسبه عملیات")]').click();

    const machine = $(byTestId('machine-profile-select'));
    const material = $(byTestId('material-profile-select'));
    await machine.waitForDisplayed();
    await material.waitForDisplayed();

    const machineOptions = await machine.$$('option');
    const materialOptions = await material.$$('option');
    const machineOption = await Promise.all(machineOptions.map(async (option) => ({
      value: await option.getAttribute('value'),
      text: await option.getText()
    }))).then((items) => items.find((item) => item.text.includes('E2E CO2 Machine')));
    const materialOption = await Promise.all(materialOptions.map(async (option) => ({
      value: await option.getAttribute('value'),
      text: await option.getText()
    }))).then((items) => items.find((item) => item.text.includes('E2E MDF 3mm')));

    assert.ok(machineOption?.value, 'machine profile should be loaded from SQLite');
    assert.ok(materialOption?.value, 'material profile should be loaded from SQLite');
    await machine.selectByAttribute('value', machineOption.value);
    await material.selectByAttribute('value', materialOption.value);

    await machine.selectByAttribute('value', '');
    assert.equal(await machine.getValue(), '', 'clearing a profile should be possible');
    await machine.selectByAttribute('value', machineOption.value);
    await material.selectByAttribute('value', materialOption.value);

    const numericInputs = await $('input[type="number"]');
    assert.ok(numericInputs.length >= 5, 'DXF estimator numeric controls should be rendered');
    assert.equal(await numericInputs[0].getValue(), '1250');
    assert.equal(await numericInputs[1].getValue(), '0.4');
    assert.equal(await numericInputs[2].getValue(), '1.1');
    assert.equal(await numericInputs[3].getValue(), '1.2');
    assert.equal(await numericInputs[4].getValue(), '22');
  });
});
