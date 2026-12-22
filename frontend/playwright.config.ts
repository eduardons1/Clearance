import { defineConfig } from "@playwright/test";

// Runs locally against a running stack (compose, or `pnpm dev` with the API up). Not in CI
// during M0: the test needs a live model (plan, Complexity Tracking).
export default defineConfig({
  testDir: "tests/e2e",
  // a local model on CPU can take minutes per answer
  timeout: 5 * 60 * 1000,
  reporter: "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "https://localhost",
    // Caddy's internal CA is not installed in the test browser by default.
    ignoreHTTPSErrors: true,
    // the installed Chrome, so no browser download is needed
    channel: "chrome",
    trace: "retain-on-failure",
    // fail fast when something covers the page (an error overlay) instead of waiting out
    // the whole test timeout
    actionTimeout: 30 * 1000,
  },
});
