import { execFileSync } from "node:child_process";
import { expect, test } from "@playwright/test";

test.beforeEach(() => {
  execFileSync("psql", [
    "-h",
    "127.0.0.1",
    "-U",
    "taro",
    "-d",
    "taro",
    "-c",
    "UPDATE users SET free_balance = 2, paid_balance = 0 WHERE max_user_id = 9000000000001; UPDATE readings SET status = 'cancelled' WHERE status = 'selecting' AND user_id IN (SELECT id FROM users WHERE max_user_id = 9000000000001);",
  ], { env: { ...process.env, PGPASSWORD: "taro" } });
});

async function noHorizontalScroll(page: import("@playwright/test").Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1);
  expect(overflow).toBeFalsy();
}

test("новый пользователь проходит расклад и видит магазин", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Ночная Аркана" })).toBeVisible();
  await expect(page.getByTestId("balance")).toHaveText("2");
  await noHorizontalScroll(page);
  await page.getByRole("link", { name: "Сделать расклад" }).click();
  await page.getByRole("link", { name: /Любовь и отношения/ }).click();
  await page.getByRole("button", { name: /Классическое Таро/ }).click();
  await expect(page.getByTestId("progress")).toHaveText("0/3");
  const slots = page.getByTestId("card-slot");
  await slots.nth(0).click();
  await slots.nth(3).click();
  await slots.nth(7).click();
  await expect(page.getByTestId("progress")).toHaveText("3/3");
  await page.getByRole("button", { name: "Открыть карты" }).click();
  await expect(page.getByTestId("summary")).toContainText("развлечения");
  await expect(page.getByTestId("result-card")).toHaveCount(3);
  await noHorizontalScroll(page);
  await page.screenshot({ path: `test-results/result-${test.info().project.name}.png`, fullPage: true });
  await page.goto("/");
  await page.screenshot({ path: `test-results/home-${test.info().project.name}.png`, fullPage: false });
  await page.getByRole("link", { name: "Магазин", exact: true }).click();
  await expect(page.getByRole("button", { name: "Купить" }).first()).toBeVisible();
  await expect(page.getByText("99 ₽").first()).toBeVisible();
  await noHorizontalScroll(page);
});

test("админка открывается отдельным входом", async ({ page }) => {
  await page.goto("/admin");
  await page.getByLabel("Почта").fill("admin@example.com");
  await page.getByLabel("Пароль").fill("admin");
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(page.getByText("Пользователи").first()).toBeVisible();
  await expect(page.getByText("Выручка")).toBeVisible();
});
