import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  outputDir: '../.runtime/browser-tests',
  workers: 1,
  use: {
    baseURL: process.env.SPORTSYNC_PREVIEW_URL ?? 'http://127.0.0.1:4174',
    browserName: 'chromium',
    channel: 'chrome',
  },
});
