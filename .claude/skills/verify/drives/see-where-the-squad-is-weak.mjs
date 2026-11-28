// The manager has pressed F10 and looks at the page: the board, the weak slots, the money, the short lists.
// Then the game exports again while the page is open, and the page shows the new numbers with no reload.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

export const scene = "live";

export default async function ({ page, url, scene: dir, step, saw, shot, expect }) {
  step("Open the page as the manager does after pressing F10: http://…/ (Home).");
  await page.goto(`${url}/`);
  await page.getByRole("heading", { name: "Best eleven" }).waitFor();
  const title = await page.getByRole("heading", { level: 1 }).innerText();
  saw(`heading "${title}"`);
  await shot("home");

  step("Read the board: every slot of the tactic, each with the best-fitting squad player and his score.");
  const magnets = page.locator(".pitch a.mk");
  expect((await magnets.count()) === 11, `11 magnets on the board (got ${await magnets.count()})`);
  const labels = await magnets.evaluateAll((all) => all.map((a) => a.getAttribute("aria-label")));
  labels.forEach((label) => saw(label));
  expect(labels.filter((l) => /, fit \d+$/.test(l)).length === 10, "10 slots name a player with his fit");
  expect(labels.some((l) => l.includes("Nobody plays here")), "the slot nobody can play says Nobody plays here");

  step("Spot the weak slots without reading a table: the red ring.");
  const ringed = await page.locator(".pitch a.mk:has(.ring)").evaluateAll((all) => all.map((a) => a.querySelector(".mk-badge").textContent));
  saw(`ringed magnets: ${ringed.join(", ")}`);
  expect(ringed.length === 5 && ringed.every((n) => n === "?" || Number(n) < 50), "every ringed magnet is under 50 or empty, and only those");
  const unringed = await page.locator(".pitch a.mk:not(:has(.ring)) .mk-badge").allInnerTexts();
  expect(unringed.every((n) => Number(n) >= 50), `no slot of 50 or more is ringed (${unringed.join(", ")})`);

  step("Read the club's money from the header.");
  const money = await page.locator("header .money").innerText();
  saw(money.replace(/\n/g, " | "));
  expect(money.includes("Transfer budget left\n£1.5K") && money.includes("Wage budget left\n£1K a week") && money.includes("Bank balance\n£299.3K"),
    "transfer budget, wage budget and bank balance as read from the game");

  step("Read the short lists: biggest gaps, cases to sell, contracts ending first.");
  for (const name of ["Biggest gaps", "Cases to sell", "Contracts ending first"]) {
    const sheet = page.locator("section.sheet", { has: page.getByRole("heading", { name }) });
    const rows = await sheet.locator("li.row").count();
    saw(`${name}: ${rows} rows; first: ${(await sheet.locator("li.row").first().innerText()).replace(/\n/g, " ")}`);
    expect(rows === 4, `${name} lists 4 rows`);
  }
  expect((await page.getByText("17 of 24 end on 30 May 2027").count()) === 1, "contracts heading says 17 of 24 end on 30 May 2027");

  step("Switch the board to the roles without the ball.");
  await page.getByRole("button", { name: "Without the ball" }).click();
  const dcRole = await page.locator(".pitch a.mk[href='#slot-DC'] .mk-role").innerText();
  saw(`DC magnet now shows ${dcRole}`);
  expect(dcRole !== "NCB", "the role under each magnet changes with the toggle");
  await page.getByRole("button", { name: "With the ball" }).click();

  step("Pick the ringed DML magnet: it opens that slot.");
  await page.locator(".pitch a.mk[href='#slot-DML']").click();
  await page.getByRole("heading", { name: "Depth chart" }).waitFor();
  expect(page.url().endsWith("#slot-DML"), "the DML slot opened");
  await page.getByRole("link", { name: "Home" }).click();
  await page.getByRole("heading", { name: "Best eleven" }).waitFor();

  step("Raise the minimum minutes to 450: the scores are read again, everywhere.");
  await page.getByRole("combobox", { name: "Minimum minutes" }).selectOption("450");
  await page.waitForFunction(() => !document.body.innerText.includes("Under 450 minutes"));
  const after = await page.locator(".pitch a.mk .mk-badge").allInnerTexts();
  saw(`magnets at 450 minutes: ${after.join(", ")}`);
  expect(after.filter((n) => n === "?").length > 1, "with 450 minutes few players are scored yet, shown as ? not as low scores");
  const late = await magnets.evaluateAll((all) => all.map((a) => [a.getAttribute("aria-label"), !!a.querySelector(".ring")]));
  expect(late.every(([label, ring]) => !label.includes("Not scored yet") || !ring), "a slot whose players lack minutes says Not scored yet, without the red ring");
  expect(late.every(([label, ring]) => !label.includes("Nobody plays here") || ring), "a slot nobody can play keeps the red ring");
  await shot("home-450-minutes");
  await page.getByRole("combobox", { name: "Minimum minutes" }).selectOption("45");
  await page.waitForFunction(() => document.body.innerText.includes("Under 450 minutes"));

  step("Leave the page open. The game exports again (F10's finance screen, 10:15): a newer export file arrives in the folder.");
  await page.evaluate(() => { window.__notReloaded = true; });
  const before = await page.locator("header .money").innerText();
  const text = JSON.parse(readFileSync(join(dir, "exports/20261118-094033-GameVersion-Text.json"), "utf8").replace(/^﻿/, ""));
  text.exportedAt = "2026-11-18T10:15:04";
  text.texts = text.texts.map((t) => (t === "£1.5K / £1K p/w" ? "£40K / £1.5K p/w" : t === "£299,268" ? "£310,500" : t));
  writeFileSync(join(dir, "exports/20261118-101504-GameVersion-Text.json"), JSON.stringify(text));
  saw("wrote exports/20261118-101504-GameVersion-Text.json: Transfer/Wage Budget £40K / £1.5K p/w, Overall Balance £310,500");

  step("Watch the open page, without touching it.");
  await page.waitForFunction(() => document.querySelector("header .money")?.innerText.includes("£40K"), null, { timeout: 15000 });
  const now = await page.locator("header .money").innerText();
  saw(`before: ${before.replace(/\n/g, " | ")}`);
  saw(`after:  ${now.replace(/\n/g, " | ")}`);
  expect(now.includes("£40K") && now.includes("£1.5K a week") && now.includes("£310.5K"), "the new budgets and balance are on the page");
  expect(await page.evaluate(() => window.__notReloaded === true), "the page was not reloaded (its state survived)");
  const stamp = await page.locator(".stamp-time").innerText();
  saw(stamp);
  expect(stamp === "Last export 18 Nov, 10:15", "the rail shows the new export's time");
  await shot("home-after-new-export");
}
