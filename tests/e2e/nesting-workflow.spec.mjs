import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const byTestId = (id) => $(`[data-testid="${id}"]`);

describe('LaserCalc Nesting V3 end-to-end workflow', () => {
  it('imports multiple DXFs, applies quantities, nests, previews sheets and exports verified DXFs', async () => {
    await browser.setWindowSize(1440, 1000);
    await byTestId('nav-nesting-tab').waitForDisplayed({ timeout: 15000 });
    await byTestId('nav-nesting-tab').click();

    await byTestId('nesting-add-files').click();
    await browser.waitUntil(async () => (await $$('[data-testid^="nesting-file-quantity-"]')).length === 2, {
      timeout: 15000,
      timeoutMsg: 'The trusted test fixture picker did not provide two DXF files',
    });

    const quantityInputs = await $$('[data-testid^="nesting-file-quantity-"]');
    await quantityInputs[0].setValue('2');
    await quantityInputs[1].setValue('1');
    await byTestId('nesting-setting-sheet_width_mm').setValue('100');
    await byTestId('nesting-setting-sheet_height_mm').setValue('100');

    await byTestId('nesting-output-folder').click();
    await browser.waitUntil(async () => (await $('body').getText()).includes('nesting-output'), {
      timeout: 10000,
      timeoutMsg: 'The trusted E2E output folder was not selected',
    });

    await byTestId('nesting-job-name').setValue('nesting_e2e');
    await browser.waitUntil(async () => (await $$('[data-testid^="nesting-layer-operation-"]')).length === 5, {
      timeout: 15000,
      timeoutMsg: 'DXF layer inspector did not expose the five fixture layers',
    });
    const layerOperations = {
      CUT_A: 'CUT',
      CUT_B: 'CUT',
      ENGRAVE: 'VECTOR_ENGRAVE',
      SCORE: 'SCORE',
      GUIDE: 'IGNORE',
    };
    for (const [layer, operation] of Object.entries(layerOperations)) {
      await byTestId(`nesting-layer-operation-${layer}`).selectByAttribute('value', operation);
    }
    await byTestId('nesting-start').click();

    await byTestId('nesting-result').waitForDisplayed({ timeout: 90000 });
    const resultText = await byTestId('nesting-result').getText();
    assert.match(resultText, /۳ قطعه|3 قطعه|۳/);
    assert.match(resultText, /ورق ۱|ورق 1/);
    await byTestId('nesting-sheet-0').waitForDisplayed({ timeout: 15000 });
    await byTestId('nesting-sheet-1').waitForDisplayed({ timeout: 15000 });
    await byTestId('nesting-sheet-preview-0').waitForDisplayed({ timeout: 15000 });
    await byTestId('nesting-sheet-preview-1').waitForDisplayed({ timeout: 15000 });
    await byTestId('nesting-export-success').waitForDisplayed({ timeout: 15000 });

    const outputDirectory = process.env.LASERCALC_NESTING_E2E_OUTPUT;
    assert.ok(outputDirectory, 'Nesting E2E output directory must be provided by the CI workflow');
    const outputs = fs.readdirSync(outputDirectory);
    const exportedDxfs = outputs.filter((name) => name.endsWith('.dxf'));
    const manifests = outputs.filter((name) => name.endsWith('_manifest.json'));
    assert.equal(exportedDxfs.length, 2, 'one DXF should be created for each produced sheet');
    assert.equal(manifests.length, 1, 'a source/provenance manifest should accompany the sheet DXF');
    assert.ok(fs.statSync(path.join(outputDirectory, exportedDxfs[0])).size > 0);
    const manifest = JSON.parse(fs.readFileSync(path.join(outputDirectory, manifests[0]), 'utf8'));
    assert.equal(manifest.sheet_count, 2);
    assert.equal(manifest.sheets.length, 2);
    assert.deepEqual(manifest.sheets.map((sheet) => sheet.file_name).sort(), exportedDxfs.sort());
    assert.equal(manifest.sheets.reduce((sum, sheet) => sum + sheet.parts.length, 0), 3);
    const manifestParts = manifest.sheets.flatMap((sheet) => sheet.parts);
    assert.ok(manifestParts.every((part) => part.operation_path_count === 2),
      'each part must retain both the open engraving path and closed score path');
    assert.ok(manifestParts.every((part) => part.operations.some((operation) => operation.operation === 'VECTOR_ENGRAVE' && operation.closed === false)));
    assert.ok(manifestParts.every((part) => part.operations.some((operation) => operation.operation === 'SCORE' && operation.closed === true)));
    assert.equal(manifest.ignored_source_entities.length, 2,
      'explicitly ignored source entities must be recorded in the manifest');
  });

  it('streams real placement snapshots and freezes the exact operator-approved layout', async () => {
    // Reuse the two imported files from the preceding export scenario.
    // This keeps the fixture picker out of the second run and isolates the
    // live-snapshot approval flow from native-dialog state.
    await browser.setWindowSize(1440, 1000);
    const quantities = await $$('[data-testid^="nesting-file-quantity-"]');
    assert.equal(quantities.length, 2, 'the prior scenario should leave both fixture files loaded');
    await quantities[0].setValue('4');
    await quantities[1].setValue('4');
    await byTestId('nesting-setting-sheet_width_mm').setValue('100');
    await byTestId('nesting-setting-sheet_height_mm').setValue('100');
    await byTestId('nesting-optimization-effort').selectByAttribute('value', '3');

    await browser.waitUntil(async () => (await $$('[data-testid^="nesting-layer-operation-"]')).length === 5, {
      timeout: 15000,
      timeoutMsg: 'DXF layer inspector did not expose the five fixture layers',
    });
    const layerOperations = {
      CUT_A: 'CUT',
      CUT_B: 'CUT',
      ENGRAVE: 'VECTOR_ENGRAVE',
      SCORE: 'SCORE',
      GUIDE: 'IGNORE',
    };
    for (const [layer, operation] of Object.entries(layerOperations)) {
      await byTestId(`nesting-layer-operation-${layer}`).selectByAttribute('value', operation);
    }

    const exportToggle = byTestId('nesting-export-enabled');
    await exportToggle.scrollIntoView({ block: 'center' });
    if (await exportToggle.isSelected()) await exportToggle.click();
    await byTestId('nesting-start').click();
    const livePreview = byTestId('nesting-live-preview');
    await livePreview.waitForDisplayed({ timeout: 60000 });
    // The application enables smooth scrolling globally. WebDriver's
    // scrollIntoView can therefore return while the compositor is still
    // animating the test's intentional positioning scroll. That movement
    // must settle before the live-update audit starts, otherwise it is
    // incorrectly attributed to a React snapshot commit.
    await browser.execute(() => {
      document.documentElement.style.scrollBehavior = 'auto';
      document.body.style.scrollBehavior = 'auto';
    });
    await livePreview.scrollIntoView({ block: 'center' });
    await browser.waitUntil(async () => {
      const samples = [];
      for (let index = 0; index < 4; index += 1) {
        samples.push(await browser.execute(() => window.scrollY));
        await browser.pause(50);
      }
      return samples.every((value) => Math.abs(value - samples[0]) <= 1);
    }, {
      timeout: 5000,
      interval: 100,
      timeoutMsg: 'The intentional live-preview positioning scroll did not settle',
    });
    const overflowAnchor = await browser.execute(() => {
      const target = document.querySelector('[data-testid="nesting-live-preview"]');
      return target ? getComputedStyle(document.documentElement).overflowAnchor : null;
    });
    assert.equal(overflowAnchor, 'none', 'nesting updates must disable document-level browser scroll anchoring');
    const initialSequence = Number(await livePreview.getAttribute('data-sequence'));
    await browser.execute(() => {
      const initialY = window.scrollY;
      const audit = { initialY, maxDelta: 0 };
      const record = () => {
        audit.maxDelta = Math.max(audit.maxDelta, Math.abs(window.scrollY - initialY));
      };
      const target = document.querySelector('[data-testid="nesting-live-preview"]');
      const observer = new MutationObserver(record);
      if (target) observer.observe(target, { subtree: true, childList: true, attributes: true, characterData: true });
      window.addEventListener('scroll', record, { passive: true });
      window.__laserCalcScrollAudit = { audit, observer, record };
    });
    await browser.waitUntil(async () => {
      const nextSequence = Number(await livePreview.getAttribute('data-sequence'));
      return nextSequence > initialSequence;
    }, {
      timeout: 60000,
      interval: 100,
      timeoutMsg: 'The live preview did not publish a new placement snapshot',
    });
    const scrollAudit = await browser.execute(() => {
      const state = window.__laserCalcScrollAudit;
      if (!state) return { maxDelta: Number.POSITIVE_INFINITY };
      state.observer.disconnect();
      window.removeEventListener('scroll', state.record);
      delete window.__laserCalcScrollAudit;
      return state.audit;
    });
    // WebView2 reports an occasional <=10px compositor/scroll rounding adjustment
    // even after document anchoring is disabled and the viewport is restored in
    // a layout effect. Larger movement is a real operator-visible scroll jump.
    assert.ok(scrollAudit.maxDelta <= 10,
      `The document scroll position moved by ${scrollAudit.maxDelta}px during live nesting updates`);
    await browser.waitUntil(async () => {
      const button = byTestId('nesting-accept-live-layout');
      if (!(await button.isDisplayed()) || !(await button.isEnabled())) return false;
      // Accept inside the readiness poll to avoid losing the race to a fast
      // optimizer that can finish between waitUntil and a separate click.
      await button.scrollIntoView({ block: 'center' });
      await button.click();
      return true;
    }, { timeout: 60000, interval: 100, timeoutMsg: 'A complete live layout was never available for operator acceptance' });
    const approvalNotice = byTestId('nesting-notice');
    await browser.waitUntil(async () => {
      if (!(await approvalNotice.isExisting())) return false;
      await approvalNotice.scrollIntoView({ block: 'center' });
      const noticeText = await approvalNotice.getText();
      return noticeText.includes('درخواست تأیید چیدمان در حال ارسال است')
        || noticeText.includes('درخواست تأیید ارسال شد')
        || noticeText.includes('چیدمان زنده‌ای که تأیید کردی')
        || noticeText.includes('موتور دیگر در حال بهینه‌سازی نیست');
    }, { timeout: 10000, interval: 100, timeoutMsg: 'The UI did not acknowledge the operator acceptance request' });
    await byTestId('nesting-result').waitForDisplayed({ timeout: 60000 });
    assert.equal(await byTestId('nesting-live-preview').isDisplayed(), true,
      'the final live preview must remain mounted after completion to prevent a page-height collapse');
    assert.match(await byTestId('nesting-live-preview').getText(), /آخرین پیش‌نمایش حفظ‌شده/);
    const resultText = await byTestId('nesting-result').getText();
    assert.match(resultText, /اعتبارسنجی کامل|کامل/);
    await approvalNotice.scrollIntoView({ block: 'center' });
    assert.match(await approvalNotice.getText(), /چیدمان زنده‌ای که تأیید کردی/);
  });

  it('runs the verified UI/RPC workflow with DXF export disabled', async () => {
    await browser.refresh();
    await browser.setWindowSize(1440, 1000);
    await byTestId('nav-nesting-tab').waitForDisplayed({ timeout: 15000 });
    await byTestId('nav-nesting-tab').click();

    await byTestId('nesting-add-files').click();
    await browser.waitUntil(async () => (await $$('[data-testid^="nesting-file-quantity-"]')).length === 2, {
      timeout: 15000,
      timeoutMsg: 'The trusted test fixture picker did not provide two DXF files',
    });

    await byTestId('nesting-setting-sheet_width_mm').setValue('100');
    await byTestId('nesting-setting-sheet_height_mm').setValue('100');
    await browser.waitUntil(async () => (await $$('[data-testid^="nesting-layer-operation-"]')).length === 5, {
      timeout: 15000,
      timeoutMsg: 'DXF layer inspector did not expose the five fixture layers',
    });
    const layerOperations = {
      CUT_A: 'CUT',
      CUT_B: 'CUT',
      ENGRAVE: 'VECTOR_ENGRAVE',
      SCORE: 'SCORE',
      GUIDE: 'IGNORE',
    };
    for (const [layer, operation] of Object.entries(layerOperations)) {
      await byTestId(`nesting-layer-operation-${layer}`).selectByAttribute('value', operation);
    }

    const exportToggle = byTestId('nesting-export-enabled');
    await exportToggle.scrollIntoView({ block: 'center' });
    if (await exportToggle.isSelected()) await exportToggle.click();
    assert.equal(await exportToggle.isSelected(), false, 'DXF export must be disabled for this scenario');

    await byTestId('nesting-start').click();
    await byTestId('nesting-result').waitForDisplayed({ timeout: 90000 });

    const resultText = await byTestId('nesting-result').getText();
    assert.match(resultText, /قطعه/);
    await byTestId('nesting-sheet-0').waitForDisplayed({ timeout: 15000 });
    assert.equal(await byTestId('nesting-export-success').isExisting(), false,
      'the UI must not claim an export when export was disabled');
  });

  it('cancels an active nesting job and returns the UI to its ready state', async () => {
    const quantities = await $$('[data-testid^="nesting-file-quantity-"]');
    assert.equal(quantities.length, 2, 'the previous scenario should leave both DXF fixtures loaded');
    await quantities[0].setValue('20');
    await quantities[1].setValue('20');
    await byTestId('nesting-setting-sheet_width_mm').setValue('100');
    await byTestId('nesting-setting-sheet_height_mm').setValue('100');
    await byTestId('nesting-optimization-effort').selectByAttribute('value', '5');

    await byTestId('nesting-start').click();
    await byTestId('nesting-cancel').waitForDisplayed({ timeout: 15000 });
    await byTestId('nesting-cancel').click();
    await browser.waitUntil(async () => {
      const notice = byTestId('nesting-notice');
      return (await notice.isExisting()) && (await notice.getText()).includes('عملیات چیدمان لغو شد');
    }, { timeout: 30000, interval: 100, timeoutMsg: 'The cancelled nesting job did not return a cancellation status to the UI' });
    await byTestId('nesting-start').waitForDisplayed({ timeout: 10000 });
    assert.equal(await byTestId('nesting-cancel').isExisting(), false,
      'the cancel control must disappear after the job has stopped');
  });

});

