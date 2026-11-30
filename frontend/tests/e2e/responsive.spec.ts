import { expect, test } from "@playwright/test";

test("mobile layout: landing, registration and bottom navigation", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  expect(overflow).toBeFalsy();

  await page.goto("/register");
  await page.getByLabel("Name").fill("Mobile");
  await page.getByLabel("Email").fill(`mobile-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill("Wardrobe2027");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/onboarding/);
  // Finish onboarding quickly (each step waits for the next to render).
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: /College student/ }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("Your style, in a few taps.")).toBeVisible();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Start adding clothes" }).click();
  await expect(page).toHaveURL(/wardrobe\/add/);

  const nav = page.getByRole("navigation", { name: "Mobile" });
  await expect(nav).toBeVisible();
  await nav.getByRole("link", { name: "Outfits" }).click();
  await expect(page).toHaveURL(/\/app\/outfits/);
  await nav.getByRole("link", { name: "Assistant" }).click();
  await expect(page.getByRole("heading", { name: "Ask about your wardrobe" })).toBeVisible();
  const overflowApp = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  expect(overflowApp).toBeFalsy();
});
