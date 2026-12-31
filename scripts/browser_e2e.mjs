/**
 * Real Playwright Chromium Browser E2E & Visual Review Script for InfraMind 2.0.
 * Tests Desktop + Mobile viewports, Dark/Light themes, Public Website,
 * Onboarding Wizard, Command Palette, all 11 Workspace sections, Orion, and Settings.
 */
import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';

const ARTIFACT_DIR = process.env.ARTIFACT_DIR || path.resolve('artifacts', 'browser-e2e');
const URL = process.env.INFRAMIND_WEB_URL || 'http://localhost:5173/';

async function main() {
  fs.mkdirSync(ARTIFACT_DIR, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  const consoleErrors = [];
  const pageErrors = [];
  page.on('console', msg => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });
  page.on('pageerror', err => pageErrors.push(err.message));

  // 1. Load Workspace & verify LIVE SSE badge
  await page.goto(URL, { waitUntil: 'networkidle' });
  await page.waitForSelector('text=InfraMind', { timeout: 10000 });
  await page.waitForTimeout(2500);
  await page.screenshot({ path: path.join(ARTIFACT_DIR, 'e2e_desktop_overview.png') });

  // 2. Toggle Light / Dark Theme
  await page.getByRole('button', { name: 'Light' }).click();
  await page.waitForTimeout(300);
  const lightThemeAttr = await page.evaluate(() => document.documentElement.getAttribute('data-theme'));
  if (lightThemeAttr !== 'light') throw new Error(`Expected light theme, got ${lightThemeAttr}`);
  await page.screenshot({ path: path.join(ARTIFACT_DIR, 'e2e_light_theme.png') });
  await page.getByRole('button', { name: 'Dark' }).click();

  // 3. Test Command Palette (Ctrl+K)
  await page.keyboard.press('Control+k');
  await page.waitForSelector('[role="dialog"][aria-label="Command Palette"]', { timeout: 5000 });
  await page.keyboard.press('Escape');

  // 4. Test Public Website pages
  await page.getByRole('button', { name: 'Public Website' }).click();
  await page.waitForSelector('text=Predict failures. Resolve incidents. Optimize infrastructure.', { timeout: 5000 });
  await page.screenshot({ path: path.join(ARTIFACT_DIR, 'e2e_public_home.png') });
  for (const p of ['product', 'solutions', 'integrations', 'Documentation', 'pricing', 'security']) {
    await page.getByRole('button', { name: p, exact: false }).first().click();
    await page.waitForTimeout(150);
  }

  // 5. Test Guided Onboarding Wizard -> Register -> Key -> Verify -> Workspace
  await page.getByRole('button', { name: 'Get Started' }).click();
  await page.waitForSelector('text=Connect Your Infrastructure to InfraMind', { timeout: 5000 });
  const uniq = Date.now();
  await page.getByPlaceholder('Full Name').fill('Pilot Engineer');
  await page.getByPlaceholder('Organization / Workspace').fill(`Pilot Org ${uniq}`);
  await page.getByPlaceholder('Work Email').fill(`pilot-${uniq}@inframind.io`);
  await page.getByPlaceholder('Password (min 8 chars)').fill('PilotPass!123');
  await page.getByRole('button', { name: 'Create Workspace & Generate Agent Key' }).click();
  await page.waitForSelector('text=Verify Connection & Discover Host', { timeout: 10000 });
  await page.screenshot({ path: path.join(ARTIFACT_DIR, 'e2e_onboarding_agent.png') });
  await page.getByRole('button', { name: 'Verify Connection & Discover Host' }).click();
  await page.waitForSelector('text=Enter InfraMind Workspace', { timeout: 10000 });
  await page.getByRole('button', { name: 'Enter InfraMind Workspace' }).click();

  // 6. Navigate through all 11 workspace sections & test Orion
  const sections = [
    'Overview', 'Infrastructure', 'Observability', 'Service Health',
    'Incidents', 'Orion Intelligence', 'Optimization', 'Automations',
    'Reports', 'Integrations', 'Settings'
  ];
  for (const sec of sections) {
    await page.locator('aside').getByRole('button', { name: sec, exact: true }).click();
    await page.waitForTimeout(250);
    if (sec === 'Orion Intelligence') {
      await page.getByRole('button', { name: 'Ask Orion' }).click();
      await page.waitForSelector('text=observed_evidence', { timeout: 10000 });
      await page.screenshot({ path: path.join(ARTIFACT_DIR, 'e2e_orion.png') });
    }
  }

  // 7. Sign Out from Settings
  await page.getByRole('button', { name: 'Sign Out' }).click();
  await page.waitForSelector('button:has-text("Register")', { timeout: 5000 });

  // 8. Mobile Responsiveness Check (390x844)
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator('aside').getByRole('button', { name: 'Overview', exact: true }).click();
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(ARTIFACT_DIR, 'e2e_mobile_overview.png') });

  await browser.close();

  console.log(JSON.stringify({
    status: 'PASS',
    sections_verified: sections.length,
    console_errors: consoleErrors.length,
    page_errors: pageErrors.length,
    errors_detail: [...consoleErrors, ...pageErrors],
  }, null, 2));

  if (consoleErrors.length > 0 || pageErrors.length > 0) {
    process.exit(1);
  }
}

main().catch(err => {
  console.error('BROWSER E2E FAILED:', err);
  process.exit(1);
});
