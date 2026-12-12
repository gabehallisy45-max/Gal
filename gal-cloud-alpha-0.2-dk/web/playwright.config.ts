import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: process.env.GAL_TEST_URL ?? 'http://127.0.0.1:3012',
    headless: true,
    viewport: { width: 1440, height: 950 },
    launchOptions: process.env.GAL_CHROMIUM ? { executablePath: process.env.GAL_CHROMIUM } : undefined,
  },
});
