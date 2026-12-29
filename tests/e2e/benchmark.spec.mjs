import assert from 'node:assert/strict';

const byTestId = (id) => $(`[data-testid="${id}"]`);

describe('LaserCalc laser2 DXF workspace', () => {
  it('renders the laser2-native DXF panel and exposes the real desktop file picker', async () => {
    await browser.setWindowSize(1440, 1000);
    const dxfEntry = byTestId('nav-dxf-tab');
    await dxfEntry.waitForDisplayed();
    await dxfEntry.click();

    const panel = byTestId('dxf-engine-panel');
    await panel.waitForDisplayed();
    const picker = byTestId('dxf-pick-file');
    await picker.waitForDisplayed();
    await picker.waitForEnabled();

    const bodyText = await $('body').getText();
    assert.ok(bodyText.includes('تحلیل واقعی فایل DXF'));
    assert.ok(bodyText.includes('بدون تغییر یا چیدمان مجدد فایل'));
  });
});
