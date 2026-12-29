import assert from 'node:assert/strict';

const byTestId = (id) => $(`[data-testid="${id}"]`);

describe('LaserCalc SQLite product catalog', () => {
  it('creates a product and restores it after a WebView reload', async () => {
    await browser.setWindowSize(1440, 1000);
    await byTestId('nav-products-tab').waitForDisplayed();
    await byTestId('nav-products-tab').click();
    await byTestId('product-add').click();

    const productName = `E2E Product ${Date.now()}`;
    const sku = `E2E-${Date.now()}`;
    await byTestId('product-name').setValue(productName);
    await byTestId('product-sku').setValue(sku);
    await byTestId('product-save').click();

    await browser.waitUntil(async () => (await $('body').getText()).includes(productName), {
      timeout: 15000,
      timeoutMsg: 'The product was not listed after saving',
    });

    await browser.refresh();
    await byTestId('nav-products-tab').waitForDisplayed({ timeout: 15000 });
    await byTestId('nav-products-tab').click();
    await browser.waitUntil(async () => (await $('body').getText()).includes(productName), {
      timeout: 15000,
      timeoutMsg: 'The product was not restored from SQLite after reload',
    });

    assert.ok((await $('body').getText()).includes(sku));
  });
});
