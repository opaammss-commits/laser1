import assert from 'node:assert/strict';

const byTestId = (id) => `[data-testid="${id}"]`;

describe('LaserCalc Windows WebView2 Canvas performance benchmark', () => {
  it('renders 20,000 entities and completes the isolated 500-hit-test / 120-frame run', async () => {
    await $(byTestId('nav-benchmark-tab')).waitForDisplayed();
    await $(byTestId('nav-benchmark-tab')).click();

    const canvas = $(byTestId('benchmark-canvas'));
    await canvas.waitForDisplayed();
    const runButton = $(byTestId('benchmark-run-full'));
    await runButton.waitForEnabled();

    // The official benchmark is fixed at 20,000 entities; verify the UI fixture
    // and capture the resulting structured report from the same WebView2 process.
    await runButton.click();

    await browser.waitUntil(async () => {
      const raw = await $(byTestId('benchmark-report')).getAttribute('data-report');
      if (!raw) return false;
      try {
        const report = JSON.parse(raw);
        return Boolean(
          report.runTimestampUtc
          && report.entityCount === 20000
          && report.rafIntervalStats?.count === 120
          && report.hitTestBatchStats?.count === 500
        );
      } catch {
        return false;
      }
    }, {
      timeout: 90000,
      interval: 250,
      timeoutMsg: 'WebView2 Canvas benchmark did not complete its 20k / 500-query / 120-frame run',
    });

    const raw = await $(byTestId('benchmark-report')).getAttribute('data-report');
    const report = JSON.parse(raw);
    assert.equal(report.environmentType, 'tauri_webview2');
    assert.equal(report.entityCount, 20000);
    assert.equal(report.seed, 2026);
    assert.equal(report.stressFrames, 120);
    assert.equal(report.hitTestQueries, 500);
    assert.equal(report.allSixLayersEnabled, true);
    assert.equal(report.layersVisibleDuringRun.length, 6);
    assert.ok(report.initialLoadToPresentedMs >= 0);
    assert.ok(report.firstDrawMs >= 0);
    assert.ok(report.datasetGenerationMs >= 0);
    assert.ok(Number.isFinite(report.rafIntervalStats.p95));
    assert.ok(Number.isFinite(report.drawExecStats.p95));
    assert.ok(Number.isFinite(report.hitTestBatchStats.p95));
    assert.ok(report.geometryBufferBytes > 0);

    console.log('[ADR-004 WebView2 Canvas metrics]', JSON.stringify({
      environmentType: report.environmentType,
      entityCount: report.entityCount,
      initialLoadToPresentedMs: report.initialLoadToPresentedMs,
      firstDrawMs: report.firstDrawMs,
      hitTestP95Ms: report.hitTestBatchStats.p95,
      rafIntervalP95Ms: report.rafIntervalStats.p95,
      drawExecP95Ms: report.drawExecStats.p95,
      longTaskSupported: report.longTaskSupported,
      longTasksOver200Ms: report.longTasksOver200Ms,
      geometryBufferBytes: report.geometryBufferBytes,
    }));
  });
});
