// The manager opens the cases to sell, reads each case and its reasons beside value, wage and fit, ticks players to
// see what selling them frees up and which targets come into range, and types his own budget.
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

export const scene = "base";

export default async function ({ page, url, scene: dir, step, saw, shot, expect }) {
  step("Open the list of cases to sell: Sell in the rail.");
  await page.goto(`${url}/#home`);
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Sell" }).click();
  await page.getByRole("heading", { name: "Cases to sell", level: 1 }).waitFor();
  await shot("sell");

  step("Read each player's case: the ranking, the reasons in plain words, his value and wage beside his fit.");
  const rows = await page.locator(".s-row").evaluateAll((all) => all.map((li) => ({
    who: li.querySelector(".s-who b").textContent, line: li.querySelector(".s-who .sub").textContent,
    case: Number(li.querySelector(".meter .num").textContent), why: li.querySelector(".s-why").textContent,
    money: li.querySelector(".s-money").innerText.replace(/\n/g, ", "),
  })));
  rows.forEach((r) => saw(`${r.case}  ${r.who}: ${r.line} | ${r.why || "(no reason beyond the case)"} | ${r.money}`));
  expect(rows.length > 5 && rows.every((r, i) => i === 0 || r.case <= rows[i - 1].case), "ranked by case, highest first");
  expect(rows.slice(0, 5).every((r) => r.why.length > 0), "the top cases give their reasons in words");
  expect(rows.every((r) => /£|Unknown/.test(r.money) && /fit \d+|No slot for his position/.test(r.line)), "every row shows value and wage beside his fit");

  step("Tell a player the tactic has no slot for apart from one who fits a slot badly.");
  const mat = rows.find((r) => r.who === "Mat Mackenzie"), george = rows.find((r) => r.who === "George Alexander");
  expect(mat.line.includes("No slot for his position") && mat.why.includes("No slot in this tactic uses his position"), "Mat Mackenzie: no slot in this tactic for M (C)");
  expect(george.line.includes("ST in your best eleven, fit 44") && george.why.includes("Fits his best slot (ST) at only 44"), "George Alexander: plays ST, but fits it at only 44");
  const apart = await page.locator(".waiting li").allInnerTexts();
  saw(`too few minutes to judge: ${apart.map((t) => t.replace(/\n/g, " ")).join(", ")}`);
  expect(apart.length > 0, "players with too few minutes are listed apart, unranked");

  step("Before ticking anyone, the what-if says what to do.");
  const side = page.locator("aside .sheet").first();
  expect((await side.innerText()).includes("Tick players to see what selling them would free up."), "nothing ticked: Tick players to see what selling them would free up.");

  step("Tick Mat Mackenzie and George Alexander.");
  await page.getByRole("checkbox", { name: "What if you sold Mat Mackenzie" }).check();
  await page.getByRole("checkbox", { name: "What if you sold George Alexander" }).check();
  const whatIf = await side.innerText();
  whatIf.split("\n").forEach((l) => saw(l));
  expect(whatIf.includes("Selling 2 players frees £1.15K a week and £3K to £50K in fees."), "wages freed is the sum of the two wages; fees shown as a range");
  expect(whatIf.includes("Transfer budget\n£4.5K\nnow £1.5K") && whatIf.includes("Wage budget\n£2.15K a week\nnow £1K a week"), "only the low end of the fees is added to the transfer budget");
  expect(whatIf.includes("George Alexander is the ST in your best eleven. Nobody else is scored there."), "it names the slot he leaves and who is next there");
  expect((await side.locator(".row-open").count()) === 5 && whatIf.includes("Alex Morris"), "it lists the targets this brings into range");
  await shot("sell-two-ticked");

  step("Untick George Alexander: the sums change in place.");
  await page.getByRole("checkbox", { name: "What if you sold George Alexander" }).uncheck();
  const one = await side.innerText();
  saw(one.split("\n")[1]);
  expect(one.includes("Selling 1 player frees £350 a week and £0 to £20K in fees."), "one ticked: his wage and fee range only");
  await page.getByRole("checkbox", { name: "What if you sold Mat Mackenzie" }).uncheck();

  step("Open a player from his case: Mat Mackenzie.");
  await page.getByRole("link", { name: "Mat Mackenzie" }).click();
  await page.getByRole("heading", { name: "Mat Mackenzie" }).waitFor();
  saw((await page.locator(".p-side").innerText()).replace(/\n/g, " | "));
  expect((await page.locator(".p-side").innerText()).includes("No slot in this tactic uses his position."), "his page says no slot uses his position");
}
