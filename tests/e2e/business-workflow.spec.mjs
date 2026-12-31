import assert from 'node:assert/strict';

const byTestId = (id) => $(`[data-testid="${id}"]`);

const normalizeDisplayedAmount = (value) => value
  .replace(/[۰-۹]/g, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit)))
  .replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)))
  .replace(/[,٬٫\s]/g, '');

const waitForTransactionModalToClose = async () => {
  await browser.waitUntil(async () => {
    const dialog = $('div[role="dialog"]');
    return !(await dialog.isExisting()) || !(await dialog.isDisplayed());
  }, {
    timeout: 15000,
    timeoutMsg: 'Transaction modal did not close after saving',
  });
};

describe('LaserCalc business workflow persistence', () => {
  it('persists customer, order costs, order payment, standalone income, and workshop expense through the UI', async () => {
    // The desktop sidebar is hidden below the lg breakpoint.
    await browser.setWindowSize(1440, 1000);
    await browser.waitUntil(async () => (await byTestId('nav-customers-tab').isExisting()), {
      timeout: 15000,
      timeoutMsg: 'Desktop navigation did not become available after resizing the window',
    });
    const customerName = 'E2E Business Customer';
    const customerPhone = '09120001122';
    const orderDescription = 'E2E Laser Job';
    const expenseTitle = 'E2E Electricity Expense';

    // Create a customer and verify it appears in the persistent customer list.
    await byTestId('nav-customers-tab').click();
    await byTestId('customer-add').click();
    await byTestId('customer-name').setValue(customerName);
    await byTestId('customer-phone').setValue(customerPhone);
    await $('form[data-testid="customer-form"] button[type="submit"]').click();

    await browser.waitUntil(async () => (await $('body').getText()).includes(customerName), {
      timeout: 15000,
      timeoutMsg: 'Created customer did not appear in the customer list',
    });

    // Create an order assigned to that customer.
    await byTestId('nav-orders-tab').click();
    await byTestId('order-add').click();
    const customerSelect = await byTestId('order-customer');
    await browser.waitUntil(async () => browser.execute((name) => {
      const select = document.querySelector('[data-testid="order-customer"]');
      return select instanceof HTMLSelectElement
        && Array.from(select.options).some((option) => option.textContent?.includes(name));
    }, customerName), {
      timeout: 15000,
      timeoutMsg: 'The newly created persistent customer was not selectable for an order',
    });
    const customerOption = await browser.execute((name) => {
      const select = document.querySelector('[data-testid="order-customer"]');
      if (!(select instanceof HTMLSelectElement)) return null;
      const option = Array.from(select.options).find((item) => item.textContent?.includes(name));
      return option?.value ?? null;
    }, customerName);
    assert.ok(customerOption, 'new customer should be selectable for an order');
    await customerSelect.selectByAttribute('value', customerOption);
    await byTestId('order-description').setValue(orderDescription);
    await byTestId('order-total').setValue('50000');
    await byTestId('order-laser-cost').setValue('3000');
    await byTestId('order-other-cost').setValue('1000');
    await $('form').$('button[type="submit"]').click();

    const orderRow = $(`//tr[contains(., "${orderDescription}")]`);
    await orderRow.waitForDisplayed({ timeout: 15000 });
    await orderRow.$('button[aria-label="ثبت پرداخت یا تسویه"]').click();
    await byTestId('order-payment-amount').setValue('10000');
    await $('//button[normalize-space(.)="ثبت پرداخت"]').click();

    await browser.waitUntil(async () => {
      const rowText = await orderRow.getText();
      return normalizeDisplayedAmount(rowText).includes('10000');
    }, {
      timeout: 15000,
      timeoutMsg: 'Order payment was not reflected in the order list',
    });

    // Refund part of the received amount and verify the net paid balance.
    await orderRow.$('button[aria-label="ثبت بازپرداخت"]').click();
    await byTestId('order-refund-amount').setValue('4000');
    await $('//button[normalize-space(.)="ثبت بازپرداخت"]').click();
    await browser.waitUntil(async () => {
      const rowText = await orderRow.getText();
      return normalizeDisplayedAmount(rowText).includes('6000');
    }, {
      timeout: 15000,
      timeoutMsg: 'Partial refund was not reflected in the order net paid balance',
    });

    // Verify persisted direct costs are reflected in order profitability.
    await byTestId('nav-finance-tab').click();
    await $('//button[normalize-space(.)="سودآوری سفارش‌ها"]').click();
    const profitRow = $(`//tr[contains(., "${orderDescription}")]`);
    await profitRow.waitForDisplayed({ timeout: 15000 });
    const profitText = await profitRow.getText();
    assert.ok(
      normalizeDisplayedAmount(profitText).includes('46000'),
      `expected order profit of 46,000 Toman after direct costs, got: ${profitText}`,
    );

    // Record independent income without linking it to an order.
    const standaloneIncomeTitle = 'E2E Independent Income';
    await byTestId('finance-add-income').click();
    await byTestId('finance-amount').setValue('2500');
    await byTestId('finance-title').setValue(standaloneIncomeTitle);
    await $('//button[normalize-space(.)="ثبت تراکنش"]').click();
    await waitForTransactionModalToClose();

    // Record a separate workshop expense in the financial ledger.
    await byTestId('finance-add-expense').click();
    await byTestId('finance-amount').setValue('5000');
    await byTestId('finance-title').setValue(expenseTitle);
    await byTestId('finance-expense-category').selectByAttribute('value', 'electricity');
    await $('//button[normalize-space(.)="ثبت تراکنش"]').click();
    await waitForTransactionModalToClose();

    await $('//button[normalize-space(.)="تراکنش‌های درآمد و هزینه"]').click();
    await browser.waitUntil(async () => (await $('body').getText()).includes(expenseTitle), {
      timeout: 15000,
      timeoutMsg: 'Saved expense was not visible in the financial transaction history',
    });
    assert.ok((await $('body').getText()).includes(orderDescription));
    assert.ok((await $('body').getText()).includes(standaloneIncomeTitle));
  });
});
