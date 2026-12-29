import assert from 'node:assert/strict';

const byTestId = (id) => `[data-testid="${id}"]`;

const normalizeDigits = (value) => value
  .replace(/[۰-۹]/g, (digit) => String('۰۱۲۳۴۵۶۷۸۹'.indexOf(digit)))
  .replace(/[٫٬]/g, '.');

const waitForStock = async (row, expected) => {
  const stock = row.$('[data-testid^="inventory-stock-"]');
  await browser.waitUntil(async () => {
    const value = normalizeDigits(await stock.getText());
    return value.includes(expected) && value.includes('ورق');
  }, {
    timeout: 15000,
    interval: 200,
    timeoutMsg: `Inventory stock did not update to ${expected} sheets`,
  });
};

describe('LaserCalc Windows WebView2 persistent inventory workflow', () => {
  it('creates opening stock, records receipts and consumption, and reloads the persisted balance', async () => {
    await $('//button[contains(normalize-space(.), "مدیریت مواد و انبار")]').click();
    await $(byTestId('inventory-add-material')).waitForDisplayed();
    await $(byTestId('inventory-add-material')).click();

    await $(byTestId('inventory-material-name')).setValue('E2E Persistence MDF 3mm');
    await $(byTestId('inventory-material-type')).setValue('MDF');
    await $(byTestId('inventory-material-thickness')).setValue('3');
    await $(byTestId('inventory-material-cost')).setValue('145000');
    await $(byTestId('inventory-reorder-level')).setValue('1');
    await $(byTestId('inventory-opening-stock')).setValue('2');
    await $(byTestId('inventory-save-material')).click();

    const rowSelector = '//tr[.//td[contains(normalize-space(.), "E2E Persistence MDF 3mm")]]';
    const getRow = () => $(rowSelector);
    await getRow().waitForDisplayed();
    await waitForStock(getRow(), '2');

    await getRow().$('button[title="ورود"]').click();
    await $(byTestId('inventory-movement-quantity')).setValue('1');
    await $(byTestId('inventory-movement-note')).setValue('E2E stock receipt');
    await $(byTestId('inventory-save-movement')).click();
    await waitForStock(getRow(), '3');

    await getRow().$('button[title="مصرف"]').click();
    await $(byTestId('inventory-movement-quantity')).setValue('0.5');
    await $(byTestId('inventory-movement-note')).setValue('E2E stock consumption');
    await $(byTestId('inventory-save-movement')).click();
    await waitForStock(getRow(), '2.5');

    // Leaving and re-entering the section forces a fresh SQLite read in the UI.
    await $('//button[contains(normalize-space(.), "محاسبه و نمایش DXF")]').click();
    await $('//button[contains(normalize-space(.), "مدیریت مواد و انبار")]').click();
    const reloadedRow = $('//tr[.//td[contains(normalize-space(.), "E2E Persistence MDF 3mm")]]');
    await reloadedRow.waitForDisplayed();
    await waitForStock(reloadedRow, '2.5');

    const persistedText = normalizeDigits(await reloadedRow.getText());
    assert.match(persistedText, /E2E Persistence MDF 3mm/);
    assert.match(persistedText, /2\.5\s*ورق/);
  });
});
