import { expect, test, type Page } from '@playwright/test';

const square = (page: Page, name: string) => page.locator(`[data-cell="${name}"]`);
const history = (page: Page) => page.getByRole('region', { name: 'Move history' });
const analysis = (page: Page) => page.getByRole('region', { name: 'Engine analysis' });

async function play(page: Page) {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Play against Gal' })).toBeVisible();
  await expect(square(page, 'e2')).toHaveAttribute('aria-disabled', 'false');
}

test('white moves, live search stats, history and undo', async ({ page }) => {
  await play(page);
  await square(page, 'e2').click();
  await expect(square(page, 'e4')).toHaveAttribute('aria-label', /legal move/);
  await square(page, 'e4').click();
  await expect(history(page).getByRole('button', { name: 'e4', exact: true })).toBeVisible();
  await expect(analysis(page).getByText('Gal played')).toBeVisible();
  await expect(page.getByTestId('score')).toHaveText(/[+−]?\d\.\d{2}/);
  await expect(page.getByRole('img', { name: /Last searched move/ })).toBeVisible();
  await history(page).getByRole('button', { name: 'e4', exact: true }).click();
  await expect(history(page).getByRole('button', { name: 'Return to game' })).toBeVisible();
  await expect(square(page, 'e4')).toHaveAttribute('aria-label', /White pawn/);
  await expect(square(page, 'e4')).toHaveAttribute('aria-disabled', 'true');
  await history(page).getByRole('button', { name: 'Return to game' }).click();
  await page.getByRole('button', { name: 'Undo', exact: true }).click();
  await expect(history(page).getByText('No moves yet')).toBeVisible();
  await expect(square(page, 'e2')).toHaveAttribute('aria-label', /White pawn/);
});

test('drag-and-drop, change sides, clock, restart and resign', async ({ page }) => {
  await play(page);
  const source = (await square(page, 'd2').boundingBox())!;
  const target = (await square(page, 'd4').boundingBox())!;
  await page.mouse.move(source.x + source.width / 2, source.y + source.height / 2);
  await page.mouse.down();
  await page.mouse.move(target.x + target.width / 2, target.y + target.height / 2, { steps: 12 });
  await page.mouse.up();
  await expect(history(page).getByRole('button', { name: 'd4', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'New game' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Black', exact: true }).click();
  await page.getByLabel('Time control').selectOption('1+0');
  await page.getByRole('button', { name: 'Start game' }).click();
  await expect(page.getByText('1+0', { exact: true })).toBeVisible();
  await expect(square(page, 'a7')).toHaveAttribute('aria-disabled', 'false', { timeout: 7000 });
  await expect(history(page).locator('tbody tr button').first()).toBeVisible();
  await expect(page.locator('.clock.running')).toBeVisible();
  await page.getByRole('button', { name: 'Flip board' }).click();
  await expect(page.getByRole('button', { name: 'Flip board' })).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: 'Restart', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Restart', exact: true }).click();
  await expect(square(page, 'a7')).toHaveAttribute('aria-disabled', 'false', { timeout: 7000 });
  await page.getByRole('button', { name: 'Resign', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Resign', exact: true }).click();
  await expect(page.getByText('You resigned')).toBeVisible();
});

test('FEN validation and underpromotion', async ({ page }) => {
  await play(page);
  await page.getByRole('button', { name: 'Import FEN' }).click();
  await page.getByLabel('Position FEN').fill('not a position');
  await page.getByRole('button', { name: 'Load position' }).click();
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText('valid six-field');
  await page.getByLabel('Position FEN').fill('1r5k/P7/8/8/8/8/8/7K w - - 0 1');
  await page.getByRole('button', { name: 'Load position' }).click();
  await expect(square(page, 'a7')).toHaveAttribute('aria-label', /White pawn/);
  await square(page, 'a7').click();
  await square(page, 'b8').click();
  await page.getByRole('button', { name: 'Knight', exact: true }).click();
  await expect(history(page).getByRole('button', { name: 'axb8=N', exact: true })).toBeVisible();
  await expect(page.getByText('Insufficient material', { exact: false })).toBeVisible();
});

test('settings and PGN analysis, including stop and later search', async ({ page }) => {
  await page.goto('/settings');
  await expect(page.getByRole('heading', { name: 'Engine settings' })).toBeVisible();
  await page.getByRole('radio', { name: /Competitive/ }).check();
  await page.getByRole('button', { name: 'Save settings' }).click();
  await expect(page.getByText('Settings saved.')).toBeVisible();
  await page.getByRole('link', { name: 'Analysis' }).click();
  await page.getByRole('button', { name: 'Load PGN' }).click();
  await page.getByLabel('Game PGN').fill('1. e4 e5 2. Nf3 Nc6 *');
  await page.getByRole('button', { name: 'Load game', exact: true }).click();
  await expect(history(page).getByRole('button', { name: 'Nc6', exact: true })).toBeVisible();
  await history(page).getByRole('button', { name: 'Previous position' }).click();
  await expect(history(page).getByRole('button', { name: 'Nf3', exact: true })).toHaveAttribute('aria-current', 'step');
  await analysis(page).getByRole('button', { name: 'Analyze', exact: true }).click();
  await expect(analysis(page).getByText('Gal is calculating')).toBeVisible({ timeout: 3500 });
  await analysis(page).getByRole('button', { name: 'Stop', exact: true }).click();
  await expect(analysis(page).getByRole('button', { name: 'Analyze', exact: true })).toBeVisible();
  await analysis(page).getByRole('button', { name: 'Analyze', exact: true }).click();
  await expect(analysis(page).getByText('Principal variation', { exact: true })).toBeVisible();
  await expect(analysis(page).getByText('Competitive', { exact: true })).toBeVisible();
});

test('layout fits 390, 768 and 1440 pixels and analysis collapses on touch', async ({ browser }) => {
  const context = await browser.newContext({ baseURL: test.info().project.use.baseURL, hasTouch: true, viewport: { width: 390, height: 844 } });
  const page = await context.newPage();
  await play(page);
  for (const width of [390, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(page.locator('.board-frame')).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    const parent = (await page.locator('.board-frame').boundingBox())!;
    expect(Math.abs(parent.width - parent.height)).toBeLessThan(2);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await square(page, 'e2').tap();
  await expect(square(page, 'e4')).toHaveAttribute('aria-label', /legal move/);
  await page.getByRole('button', { name: 'Toggle analysis panel' }).tap();
  await expect(analysis(page).getByRole('button', { name: 'Analyze', exact: true })).toBeHidden();
  await context.close();
});

test('copy clean PGN and review a complete game with playable variations', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await page.goto('/review');
  await expect(page.getByRole('heading', { name: 'Game review' })).toBeVisible();
  await page.getByRole('button', { name: 'Load PGN' }).click();
  await page.getByLabel('Game PGN').fill(
    '[SetUp "1"]\n[FEN "4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16"]\n[Result "1-0"]\n\n16. Qb8+ Nxb8 17. Rd8# 1-0',
  );
  await page.getByRole('button', { name: 'Load game', exact: true }).click();
  await page.getByRole('button', { name: 'Copy PGN', exact: true }).click();
  await expect(page.getByRole('link', { name: 'Open Chess.com Analysis' })).toHaveAttribute('href', 'https://www.chess.com/analysis');
  const clipboard = await page.evaluate(() => navigator.clipboard.readText());
  expect(clipboard).toContain('[FEN "4kb1r');
  expect(clipboard).toContain('16. Qb8+ Nxb8 17. Rd8# 1-0');
  expect(clipboard).not.toContain('Only Move');

  await page.getByRole('button', { name: 'Review game', exact: true }).click();
  const summary = page.getByRole('region', { name: 'Review summary' });
  await expect(summary.getByText('3 / 3 analyzed')).toBeVisible({ timeout: 12000 });
  const detail = page.getByRole('region', { name: 'Move review' });
  await history(page).getByRole('button', { name: /Nxb8/ }).click();
  await expect(detail.getByText('Only Move', { exact: true })).toBeVisible();
  await history(page).getByRole('button', { name: /Rd8#/ }).click();
  await expect(detail.getByText('Top', { exact: true })).toBeVisible();
  await expect(detail.getByText('+M1', { exact: true }).first()).toBeVisible();
  await page.reload();
  await expect(summary.getByText('3 / 3 analyzed')).toBeVisible();

  await page.getByRole('button', { name: 'Load PGN' }).click();
  await page.getByLabel('Game PGN').fill('1. f3 e5 2. g4 Qh4# 0-1');
  await page.getByRole('button', { name: 'Load game', exact: true }).click();
  await page.getByRole('button', { name: 'Review game', exact: true }).click();
  await expect(summary.getByText('4 / 4 analyzed')).toBeVisible({ timeout: 12000 });
  await history(page).getByRole('button', { name: /g4/ }).click();
  await expect(detail.getByText('Horrible', { exact: true })).toBeVisible();
  await detail.getByRole('button', { name: 'Show engine move' }).click();
  await expect(square(page, 'g4')).toHaveAttribute('aria-label', /empty/);
  await expect(page.getByText(/Engine recommends/)).toBeVisible();
});


test('engine navigation and four engine profiles', async ({ page }) => {
  await play(page);
  const navigation = page.getByRole('navigation', { name: 'Main navigation' });
  await expect(navigation.getByRole('link')).toHaveText(['Play', 'Analysis', 'Review', 'Settings', 'Friends']);
  await expect(page.getByText('Single-player chess against the Gal engine')).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Engine mode' }).locator('option')).toHaveText(['Tal', 'Competitive', 'Extreme', 'DK']);
});


test('private friend invite synchronizes two browsers', async ({ page, browser }) => {
  await page.goto('/friends');
  await page.getByRole('button', { name: 'Create private game' }).click();
  const invite = page.getByLabel('Share this private invite with your friend');
  await expect(invite).toHaveValue(/\/friends#/);
  const guestContext = await browser.newContext();
  try {
    const guest = await guestContext.newPage();
    await guest.goto(await invite.inputValue());
    await guest.getByRole('button', { name: 'Join game' }).click();
    await expect(page.getByRole('status')).toHaveText('Your turn');
    await square(page, 'e2').click();
    await square(page, 'e4').click();
    await expect(guest.getByRole('status')).toHaveText('Your turn');
    await expect(square(guest, 'e4')).toHaveAttribute('aria-label', /White pawn/);
    await square(guest, 'e7').click();
    await square(guest, 'e5').click();
    await expect(square(page, 'e5')).toHaveAttribute('aria-label', /Black pawn/);
    await guest.reload();
    await expect(square(guest, 'e5')).toHaveAttribute('aria-label', /Black pawn/);
  } finally { await guestContext.close(); }
});


test('five mobile navigation tabs fit one row on engine and friends pages', async ({ page }) => {
  for (const width of [320, 390, 430]) {
    await page.setViewportSize({ width, height: 844 });
    for (const path of ['/', '/friends', '/settings']) {
      await page.goto(path);
      const nav = page.getByRole('navigation', { name: 'Main navigation' });
      const links = nav.getByRole('link');
      await expect(links).toHaveCount(5);
      const boxes = await links.evaluateAll(items => items.map(item => {
        const rect = item.getBoundingClientRect();
        return { top: rect.top, bottom: rect.bottom, left: rect.left, right: rect.right };
      }));
      expect(Math.max(...boxes.map(box => box.top)) - Math.min(...boxes.map(box => box.top))).toBeLessThan(1);
      const headerBottom = await page.locator('.site-header').evaluate(el => el.getBoundingClientRect().bottom);
      for (const box of boxes) {
        expect(box.left).toBeGreaterThanOrEqual(0);
        expect(box.right).toBeLessThanOrEqual(width);
        expect(box.bottom).toBeLessThanOrEqual(headerBottom + 1);
      }
    }
  }
});


test('checkmate displays both king markers in a friend game', async ({ page, browser }) => {
  await page.goto('/friends');
  await page.getByRole('button', { name: 'Create private game' }).click();
  const invite = page.getByLabel('Share this private invite with your friend');
  await expect(invite).toHaveValue(/\/friends#/);
  const context = await browser.newContext();
  try {
    const guest = await context.newPage();
    await guest.goto(await invite.inputValue());
    await guest.getByRole('button', { name: 'Join game' }).click();
    for (const [side, from, to] of [[page, 'f2', 'f3'], [guest, 'e7', 'e5'], [page, 'g2', 'g4'], [guest, 'd8', 'h4']] as const) {
      await expect(side.getByRole('status')).toHaveText('Your turn');
      await square(side, from).click();
      await square(side, to).click();
    }
    for (const side of [page, guest]) {
      await expect(square(side, 'e1').getByRole('img', { name: 'Checkmated king' })).toBeVisible();
      await expect(square(side, 'e8').getByRole('img', { name: 'Winning king' })).toBeVisible();
      await expect(side.getByRole('status')).toContainText('0-1');
    }
    await expect(page.locator('.gal-mate-confetti')).toHaveCount(0);
    await guest.reload();
    await expect(square(guest, 'e8').getByRole('img', { name: 'Winning king' })).toBeVisible();
    await expect(guest.locator('.gal-mate-confetti')).toHaveCount(0);
  } finally { await context.close(); }
});
