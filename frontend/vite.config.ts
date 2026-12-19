import { defineConfig } from 'vite';

// Django compares the browser's Origin with the request's Host for unsafe methods.
const proxy = {
  '/api': { target: process.env.SPORTSYNC_API_TARGET || 'http://127.0.0.1:8004', changeOrigin: false },
};

const headers = {
  'Cross-Origin-Opener-Policy': 'same-origin-allow-popups',
  'Referrer-Policy': 'no-referrer-when-downgrade',
};

export default defineConfig({
  server: { proxy, headers },
  preview: { proxy, headers },
});
