import assert from 'node:assert/strict';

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

    await $('button*=تحلیل فایل DXF').click();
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

    const numericInputs = await $$('input[type="number"]');
    assert.ok(numericInputs.length >= 5, 'DXF estimator numeric controls should be rendered');
    assert.equal(await numericInputs[0].getValue(), '1250');
    assert.equal(await numericInputs[1].getValue(), '0.4');
    assert.equal(await numericInputs[2].getValue(), '1.1');
    assert.equal(await numericInputs[3].getValue(), '1.2');
    assert.equal(await numericInputs[4].getValue(), '22');
  });
});
