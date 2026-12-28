import { defineConfig, devices } from "@playwright/test";

const WEB = 3100;
const API = 8100;

// Runs the built app against the real API with a stand-in for the models (scripts/demo_backend.py).
// `pnpm e2e` builds first, because the API address is fixed at build time.
export default defineConfig({
  testDir: "tests/e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  use: { baseURL: `http://localhost:${WEB}`, trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", use: { ...devices["Pixel 7"] } },
  ],
  webServer: [
    {
      command: `uv run python scripts/demo_backend.py --port ${API} --seconds 4`,
      cwd: "..",
      url: `http://localhost:${API}/api/health`,
    },
    {
      command: `pnpm build && pnpm start --port ${WEB}`,
      env: { TARTAL_API_URL: `http://localhost:${API}` },
      url: `http://localhost:${WEB}`,
      timeout: 180_000,
    },
  ],
});
