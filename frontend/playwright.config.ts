import { defineConfig, devices } from "@playwright/test";
import { resolve } from "node:path";

const python = process.env.RACKSMITH_TEST_PYTHON ? `"${process.env.RACKSMITH_TEST_PYTHON}"` : "python";
const external = process.env.RACKSMITH_E2E_EXTERNAL === "1";
const channel = process.env.RACKSMITH_BROWSER_CHANNEL;
const launchOptions = { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] };

export default defineConfig({
  testDir: "./tests",
  timeout: 45_000,
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop-chrome", use: { ...devices["Desktop Chrome"], channel, launchOptions } },
    { name: "iphone-viewport", use: { ...devices["iPhone 14"], browserName: "chromium", channel, launchOptions } },
  ],
  webServer: external ? [] : [
    { command: `${python} -m uvicorn racksmith.api:app --app-dir backend --host 127.0.0.1 --port 8000`,
      cwd: resolve(__dirname, ".."), url: "http://127.0.0.1:8000/healthz", reuseExistingServer: !process.env.CI, timeout: 60_000 },
    { command: "npm run dev -- --hostname 127.0.0.1", cwd: __dirname, url: "http://127.0.0.1:3000",
      env: { NEXT_PUBLIC_API_URL: "http://127.0.0.1:8000" }, reuseExistingServer: !process.env.CI, timeout: 120_000 },
  ],
});
