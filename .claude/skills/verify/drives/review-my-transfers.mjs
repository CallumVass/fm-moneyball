// The manager opens Transfers, reads what the season's deals came to, the players signed with their fee and fit,
// and the players who left. Then a second export of the same deals arrives: nothing is listed twice.
import { copyFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

export const scene = "live";

export default async function ({ page, url, scene: dir, step, saw, shot, expect }) {
  step("Open Transfers in the rail.");
  await page.goto(`${url}/#home`);
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Transfers" }).click();
  await page.getByRole("heading", { name: "Transfers", level: 1 }).waitFor();
  await shot("transfers");

  step("Read what the season's deals came to.");
  const totals = (await page.locator("header .money").innerText()).replace(/\n/g, " | ");
  saw(totals);
  saw(await page.locator(".summary").innerText());
  expect(totals === "Spent | £5K | Received | £0 | Net | −£5K", "spent £5K, received £0, net −£5K");
  expect((await page.locator(".summary").innerText()).includes("1 fee is undisclosed and not counted."), "the undisclosed fee is said, not counted as free");

  step("Read the players signed: date, club, fee, and how each fits now.");
  const read = (sel) => page.locator(`${sel} .tr-row`).evaluateAll((all) => all.map((li) => li.innerText.replace(/\n+/g, " | ")));
  const ins = await read(".tr-in");
  ins.forEach(saw);
  expect(ins.length === 10 && (await page.locator(".tr-in h2").innerText()) === "In (10)", "ten signings, as the game lists");
  const fees = ins.reduce((sum, row) => sum + (row.endsWith("£5K") ? 5000 : 0), 0);
  expect(fees === 5000, "the listed fees add up to the £5K spent");
  expect(ins.some((r) => r.startsWith("George Alexander | 13 Jul 2026, from Hornchurch") && r.includes("ST") && r.includes("44") && r.endsWith("£5K")), "George Alexander: from Hornchurch, fits ST at 44, £5K");
  expect(ins.some((r) => r.startsWith("Brad Withers | 3 Aug 2026, a free agent") && r.includes("Not in your first-team squad") && r.endsWith("Free")), "a signing outside the first-team squad says so");

  step("Read the players who left.");
  const outs = await read(".tr-out");
  outs.forEach(saw);
  expect(outs.length === 4, "four players out");
  expect(outs.some((r) => r === "Owen Dean | 13 Jul 2026, to Yeovil | Undisclosed"), "Owen Dean's blank fee reads Undisclosed");
  expect(outs.some((r) => r === "Harry Cooksley | 28 Jun 2026, released | Free"), "a June deal is in the season the game files it under");

  step("Press F10 again in the game: the same deals are exported a second time.");
  const exports = join(dir, "exports");
  for (const file of readdirSync(exports).filter((f) => f.startsWith("20261118-094020-")))
    copyFileSync(join(exports, file), join(exports, file.replace("20261118-094020-", "20261118-094120-")));
  await page.waitForTimeout(7000);
  const again = await read(".tr-in");
  saw(`after the second export: ${again.length} in, ${(await read(".tr-out")).length} out`);
  expect(again.length === 10 && (await read(".tr-out")).length === 4, "each deal is still listed once");
  expect((await page.locator("header .money").innerText()).includes("£5K"), "the sums have not doubled");

  step("Open a signing still in the squad: George Alexander.");
  await page.locator(".tr-in").getByRole("link", { name: "George Alexander" }).click();
  await page.getByRole("heading", { name: "George Alexander", level: 1 }).waitFor();
  await shot("signing-opened");
  expect(page.url().includes("#player-"), "his player page opens");
  expect((await page.locator("input, textarea").evaluateAll((all) => all.filter((i) => i.type !== "checkbox").length)) === 0, "nothing can be typed in");
}
