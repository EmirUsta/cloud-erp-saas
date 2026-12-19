import { defineConfig, devices } from '@playwright/test';

const CHROMIUM_YOLU = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined;
const MOBIL_ETIKET = /@mobil/;

export default defineConfig({
  testDir: './e2e',
  outputDir: './e2e/test-results',
  workers: 1,
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:3100',
    launchOptions: {
      executablePath: CHROMIUM_YOLU,
    },
    headless: true,
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'masaustu',
      outputDir: './e2e/test-results/masaustu',
      testIgnore: [/\.mobil\.spec\.ts$/],
      grepInvert: MOBIL_ETIKET,
      use: {
        viewport: { width: 1280, height: 900 },
      },
    },
    {
      name: 'mobil',
      outputDir: './e2e/test-results/mobil',
      grep: MOBIL_ETIKET,
      use: {
        ...devices['Pixel 7'],
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
});
