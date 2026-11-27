import { expect, test, type Page } from "@playwright/test";

const PASSWORD = process.env.E2E_PASSWORD ?? "MedOps-Demo-2026"; // seed default (.env.example)
const API = process.env.E2E_API_URL ?? "http://localhost:8001";
// Next 16 keeps recently visited routes mounted but hidden (instant back navigation), so
// text queries must ignore hidden copies.
const shown = (page: Page, text: string | RegExp) => page.getByText(text).filter({ visible: true });
const unique = () => `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

async function signIn(page: Page, email: string, next = "/") {
  await page.goto(`/login?next=${encodeURIComponent(next)}`);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"));
}

async function upload(page: Page, sample: string, extraLine: string) {
  await page.goto("/documents");
  await page.getByRole("button", { name: sample }).click();
  const text = page.getByLabel("Document text");
  await text.fill(`${await text.inputValue()}${extraLine}\n`); // unique: duplicates are refused
  await page.getByRole("button", { name: "Classify and extract" }).click();
  await page.waitForURL(/\/documents\/[0-9a-f-]{36}$/);
  // The URL changes before the list unmounts: wait for content only the detail page has.
  await expect(page.getByRole("heading", { name: "Why this indicator" })).toBeVisible();
}

test("unauthenticated visitors are sent to sign in, then back", async ({ page }) => {
  await page.goto("/tasks");
  await expect(page).toHaveURL(/\/login\?next=%2Ftasks/);
  await page.getByLabel("Email").fill("staff@example.com");
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/tasks$/);
  await expect(page.getByRole("heading", { name: "Tasks" })).toBeVisible();
});

test("document intake: review, correct, approve, and the automation creates a task", async ({ page }) => {
  await signIn(page, "admin@example.com");
  await upload(page, "Referral (labelled)", `Reference: e2e-${unique()}`);
  await expect(shown(page, "Needs review")).toBeVisible();

  // No MRN in the sample -> the reviewer picks the (synthetic) patient by MRN.
  await page.getByLabel("Another patient, by MRN").check();
  await page.getByLabel("Patient MRN").fill("MRN-00000002");
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(shown(page, /^Approved on /)).toBeVisible();

  // The worker container delivers the outbox event; the task appears without a page action.
  await page.goto("/tasks");
  await expect(async () => {
    await page.reload();
    await expect(page.getByText("Book a Cardiology appointment for an approved referral").first()).toBeVisible({
      timeout: 2_000,
    });
  }).toPass({ timeout: 30_000 });
});

test("a prompt-injection document is flagged and the model is not used", async ({ page }) => {
  await signIn(page, "staff@example.com");
  await upload(page, "Prompt injection", `Reference: e2e-${unique()}`);
  await expect(shown(page, "low confidence")).toBeVisible();
  await expect(shown(page, "0 model calls")).toBeVisible();
  await expect(shown(page, "document contains instruction-like text (possible prompt injection)")).toBeVisible();
  await expect(shown(page, "Needs review")).toBeVisible(); // nothing applied automatically
});

test("clinician role cannot use operations pages", async ({ page }) => {
  await signIn(page, "provider@example.com");
  await page.goto("/documents");
  await expect(shown(page, "Document intake is handled by operations staff and administrators.")).toBeVisible();
  await page.goto("/tasks");
  await expect(shown(page, "Operational tasks are handled by operations staff and administrators.")).toBeVisible();
});

test("security headers are sent by the console and the API", async ({ request }) => {
  const web = await request.get("/login");
  expect(web.headers()["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(web.headers()["x-frame-options"]).toBe("DENY");
  expect(web.headers()["x-powered-by"]).toBeUndefined();

  const api = await request.get(`${API}/health/ready`);
  expect(api.status()).toBe(200);
  expect(api.headers()["x-content-type-options"]).toBe("nosniff");
  expect(api.headers()["x-request-id"]).toBeTruthy();
  expect((await request.get(`${API}/docs`)).status()).toBe(404); // production: no interactive docs
});

test("login attempts are rate limited per account", async ({ request }) => {
  const body = { email: `nobody-${unique()}@example.com`, password: "wrong-password" };
  const statuses: number[] = [];
  for (let i = 0; i < 11; i++) {
    statuses.push((await request.post(`${API}/api/v1/auth/login`, { data: body })).status());
  }
  expect(statuses.slice(0, 10)).toEqual(Array(10).fill(401));
  expect(statuses[10]).toBe(429);
});
