import assert from 'node:assert/strict';

const byTestId = (id) => $(`[data-testid="${id}"]`);

describe('LaserCalc persistent machine profiles', () => {
  it('creates a machine profile and reloads it from SQLite', async () => {
    await browser.setWindowSize(1440, 1000);
    const machineNav = byTestId('nav-machines-tab');
    await machineNav.waitForDisplayed();
    await machineNav.click();

    await byTestId('machine-add').click();
    await byTestId('machine-name').setValue('E2E Persistent CO2 Machine');
    await byTestId('machine-work-width').setValue('90');
    await byTestId('machine-laser-rate').setValue('50000');
    await byTestId('machine-save').click();

    await browser.waitUntil(async () => (
      (await $('body').getText()).includes('E2E Persistent CO2 Machine')
    ), {
      timeout: 15000,
      timeoutMsg: 'The saved machine profile did not appear in the machine list',
    });

    // A full WebView reload discards React state; the profile must return from SQLite.
    await browser.refresh();
    await byTestId('nav-machines-tab').waitForDisplayed({ timeout: 15000 });
    await byTestId('nav-machines-tab').click();
    await browser.waitUntil(async () => (
      (await $('body').getText()).includes('E2E Persistent CO2 Machine')
    ), {
      timeout: 15000,
      timeoutMsg: 'The machine profile was not restored from SQLite after reload',
    });

    const bodyText = await $('body').getText();
    assert.ok(bodyText.includes('۹۰×'));
    assert.ok(bodyText.includes('۵۰۰۰۰ تومان / متر'));
  });
});
