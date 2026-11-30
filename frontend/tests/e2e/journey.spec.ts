import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

/**
 * Full user journey against the real application (no mocks): register -> onboarding -> upload real image
 * files -> background CV analysis -> correct attributes -> recommendations -> save -> gap analysis ->
 * budget optimisation -> assistant -> persistence checks.
 */
const dir = path.dirname(fileURLToPath(import.meta.url));
const fixture = (name: string) => path.join(dir, "fixtures", name);

const WARDROBE: { file: string; type: string; colors: string[] }[] = [
  { file: "white-tee.jpg", type: "T-shirt", colors: ["white"] },
  { file: "navy-shirt.jpg", type: "Formal shirt", colors: ["navy"] },
  { file: "charcoal-trousers.jpg", type: "Formal trousers", colors: ["charcoal"] },
  { file: "blue-jeans.jpg", type: "Jeans", colors: ["denim blue"] },
  { file: "white-sneakers.jpg", type: "Sneakers", colors: ["white"] },
  { file: "black-formal-shoes.jpg", type: "Formal shoes", colors: ["black"] },
];

async function register(page: Page) {
  const email = `e2e-${Date.now()}@example.com`;
  await page.goto("/");
  await page.getByRole("link", { name: "Get started" }).click();
  await page.getByLabel("Name").fill("Riya");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("Wardrobe2027");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/onboarding/);
  return email;
}

test("complete StyleIQ user journey", async ({ page }) => {
  const email = await register(page);

  // Onboarding (progressive, four short steps).
  await page.getByRole("button", { name: /Menswear/ }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: /Working professional/ }).click();
  await expect(page.getByLabel("How often: Office")).toHaveValue("most_days");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Minimalist" }).click();
  await page.getByRole("button", { name: "navy", exact: true }).first().click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Monthly clothing budget (₹)").fill("3000");
  await page.getByRole("button", { name: "Start adding clothes" }).click();
  await expect(page).toHaveURL(/\/app\/wardrobe\/add/);

  // Upload real image files through the file input.
  await page.getByLabel("Choose photos").setInputFiles(WARDROBE.map((w) => fixture(w.file)));
  await page.getByRole("button", { name: /Upload 6 photos/ }).click();
  // Upload + server-side validation of 6 photos; generous ceiling for slow/low-memory machines.
  await expect(page.getByRole("heading", { name: "Added 6 items" })).toBeVisible({ timeout: 600_000 });

  // Wait for background analysis (real FashionSigLIP inference in the API worker) to finish.
  await page.goto("/app/wardrobe");
  await expect(page.getByText("6 items")).toBeVisible();
  await expect(page.locator("a[href^='/app/wardrobe/']:not([href$='/add'])")).toHaveCount(6);
  await expect(page.getByText("Analysing", { exact: true })).toHaveCount(0, { timeout: 600_000 });

  // Review & correct each item's detected attributes. Corrected items are renamed "Zz ..." so that, sorted by
  // name, the next uncorrected item is always first. The photo order is unknown, so match by colour hint.
  const remaining = [...WARDROBE];
  for (let n = 0; n < WARDROBE.length; n++) {
    await page.goto("/app/wardrobe?sort=name");
    await page.locator("a[href^='/app/wardrobe/']:not([href$='/add'])").first().click();
    await expect(page.getByLabel("Name")).toBeVisible();
    expect(await page.getByLabel("Name").inputValue()).not.toMatch(/^Zz /);
    const imgSrc = await page.locator("img").first().getAttribute("src");
    expect(imgSrc).toContain("/api/v1/media/");
    // Detected colours tell us which fixture this is (the model/colour extractor saw the real pixels).
    const detected = await page.locator("form button[aria-pressed='true']:has(span[style*='background'])").allInnerTexts();
    const idx = Math.max(0, remaining.findIndex((w) => detected.map((d) => d.trim()).includes(w.colors[0])));
    const w = remaining.splice(idx, 1)[0];
    await page.getByLabel("Name").fill(`Zz ${w.colors[0]} ${w.type}`);
    await page.getByLabel("Clothing type").selectOption({ label: w.type });
    for (const b of await page.locator("form button[aria-pressed='true']:has(span[style*='background'])").all()) {
      if (!w.colors.includes((await b.innerText()).trim())) await b.click();
    }
    for (const c of w.colors) {
      const btn = page.locator("form").getByRole("button", { name: c, exact: true });
      if ((await btn.getAttribute("aria-pressed")) !== "true") await btn.click();
    }
    await page.getByRole("button", { name: /Confirm details|Save changes/ }).click();
    await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  }

  // Outfit recommendations for the office use the actual wardrobe.
  await page.goto("/app/outfits");
  await page.getByLabel("Occasion").selectOption({ label: "Office" });
  await page.getByRole("button", { name: "Recommend" }).click();
  const firstOutfit = page.getByTestId("outfit-card").first();
  await expect(firstOutfit).toBeVisible();
  await expect(firstOutfit.getByText("Office", { exact: true })).toBeVisible();
  await expect(firstOutfit).toContainText(/Formal trousers|Formal shirt|Formal shoes/);
  await firstOutfit.getByRole("button", { name: "Like" }).click();
  await firstOutfit.getByRole("button", { name: "Save" }).click();
  await expect(firstOutfit.getByRole("button", { name: "Saved" })).toBeVisible();
  await firstOutfit.getByRole("button", { name: "Why" }).click();
  await expect(firstOutfit.getByText("Score breakdown")).toBeVisible();

  // Occasion change genuinely changes results.
  await page.getByLabel("Occasion").selectOption({ label: "College" });
  await page.getByRole("button", { name: "Recommend" }).click();
  await expect(page.getByTestId("outfit-card").first().getByText("College", { exact: true })).toBeVisible();

  // Gap analysis.
  await page.goto("/app/gaps");
  await page.getByRole("button", { name: "Analyse my wardrobe" }).click();
  await expect(page.getByText("Wardrobe utility", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Occasion coverage", { exact: true }).first()).toBeVisible();
  await expect(page.getByTestId("gap-card").first()).toBeVisible();

  // Budget optimisation with ₹3,000 (defaults from the onboarding budget).
  await page.goto("/app/budget");
  await expect(page.getByLabel("Budget (₹)")).toHaveValue("3000");
  await page.getByRole("button", { name: "Find the best purchase" }).click();
  await expect(page.getByText(/Buying \d item|Keep your money|Nothing fits/).first()).toBeVisible({ timeout: 120_000 });

  // AI assistant (built-in mode when no Gemini key is configured) calls real tools.
  await page.goto("/app/assistant");
  await page.getByLabel("Message").fill("I need an outfit for a formal dinner");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByTestId("outfit-card").first()).toBeVisible({ timeout: 60_000 });

  // Persistence: saved outfit and dashboard numbers survive a fresh login.
  await page.goto("/app/settings");
  await page.getByRole("button", { name: "Log out" }).first().click();
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("Wardrobe2027");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/app$/);
  await page.goto("/app/saved");
  await expect(page.getByRole("tab", { name: "Saved (1)" })).toBeVisible();
  await expect(page.getByTestId("outfit-card")).toHaveCount(1);
  await page.goto("/app/analytics");
  await expect(page.getByText("Category distribution", { exact: true })).toBeVisible();
});
