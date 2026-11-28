// The manager picks a weak slot on Home, reads what it needs and its depth chart, sees which targets beat his best
// and which he can afford, compares one with his player stat by stat, and opens the target.
export const scene = "base";

const text = async (locator) => (await locator.innerText()).replace(/\s*\n\s*/g, " ");

export default async function ({ page, url, step, saw, shot, expect }) {
  step("Open Home and pick a weak slot from Biggest gaps: the DML row (Jack Spong 48, Junior Gyamfi +28).");
  await page.goto(`${url}/#home`);
  const row = page.locator("li.row-gap", { hasText: "DML" });
  saw(await text(row));
  await row.locator(".gain").click();
  await page.getByRole("heading", { name: "Depth chart" }).waitFor();
  expect(page.url().endsWith("#slot-DML"), "the row opened #slot-DML");
  await shot("slot-DML");

  step("Read what the slot needs: its role with the ball, without it, and the stats that count.");
  const needs = page.locator("section.needs");
  saw(await text(needs.locator(".roles")));
  const weights = await needs.locator(".weights li").allInnerTexts();
  saw(`stats by weight: ${weights.map((w) => w.replace(/\n/g, " ")).join("; ")}`);
  expect((await needs.innerText()).includes("With the ball") && (await needs.innerText()).includes("Without the ball") && weights.length >= 8,
    "both roles and the weighted stats are shown");

  step("Read the depth chart: squad players and targets ranked together on one 0 to 100 scale.");
  const rows = page.locator("ol.d-rows > li.d-row");
  const listed = await rows.evaluateAll((all) => all.map((li) => ({
    who: li.querySelector(".d-who b").textContent, tags: [...li.querySelectorAll(".tag")].map((t) => t.textContent),
    fit: li.querySelector(".d-bar .num")?.textContent ?? null, delta: li.querySelector(".d-delta").textContent,
    unscored: li.querySelector(".unscored")?.textContent ?? null,
  })));
  listed.forEach((r) => saw(`${r.who} [${r.tags.join(", ")}] ${r.unscored ?? `fit ${r.fit} ${r.delta}`}`));
  const scored = listed.filter((r) => r.fit !== null).map((r) => Number(r.fit));
  expect(scored.every((n, i) => i === 0 || n <= scored[i - 1]), "scored rows run highest fit first");
  expect(listed.some((r) => r.tags.includes("Squad") && r.fit) && listed.some((r) => r.tags.includes("Target")), "squad and targets are in the same ranking");
  expect((await page.locator(".lede").innerText()).includes("The line marks your best, 48."), "the line marks your best-eleven player, 48");

  step("Tell at a glance which targets beat him (a + against the line) and which are affordable.");
  const better = listed.filter((r) => r.delta.startsWith("+"));
  saw(`beat your best: ${better.map((r) => `${r.who} ${r.delta} (${r.tags[1]})`).join(", ")}`);
  expect(better.length >= 1 && better.every((r) => ["Within budget", "A stretch"].includes(r.tags[1])), "each target carries a budget mark");

  step("A player with too few minutes is shown as unscored, never as a low score.");
  const unscored = listed.filter((r) => r.unscored);
  expect(unscored.some((r) => r.unscored === "Not scored, 13 of 45 minutes") && unscored.every((r) => r.fit === null),
    "Billy Clifford reads Not scored, 13 of 45 minutes, with no bar or score");

  step("Lift the budget filter: untick Hide out of reach.");
  expect((await page.locator(".depth-head").innerText()).includes("4 hidden"), "4 out-of-reach targets are hidden, and it says so");
  await page.getByRole("checkbox", { name: /Hide out of reach/ }).uncheck();
  const out = page.locator("ol.d-rows .tag.a-no", { hasText: "Out of reach" });
  saw(`out of reach now shown: ${(await page.locator("li.d-row:has(.tag.a-no) .d-who b").allInnerTexts()).join(", ")}`);
  expect((await out.count()) === 4 && !(await page.locator(".depth-head").innerText()).includes("hidden"), "the 4 come back, marked Out of reach in red");
  const red = await out.first().evaluate((el) => getComputedStyle(el).color);
  expect(red === "rgb(201, 42, 26)", `the mark is marker red (${red})`);
  await shot("slot-DML-out-of-reach-shown");
  await page.getByRole("checkbox", { name: /Hide out of reach/ }).check();
  expect((await page.locator("ol.d-rows .tag.a-no").count()) === 0, "ticked again, they are hidden again");

  step("Compare in place: Junior Gyamfi (the top target) fills Compare beside the chart. Pick Charlie Rowan instead.");
  const compare = page.locator("section.compare");
  saw(await text(compare.locator(".c-head")));
  expect((await compare.locator(".c-head").innerText()).includes("Junior Gyamfi"), "the top target is compared first");
  await page.locator("li.d-row", { hasText: "Charlie Rowan" }).locator(".d-bar").click();
  saw(await text(compare.locator(".c-head")));
  const pairs = await compare.locator(".c-rows li").evaluateAll((all) => all.map((li) => li.innerText.replace(/\n/g, " ")));
  pairs.forEach((p) => saw(`percentiles (his, yours): ${p}`));
  expect((await compare.locator(".c-head").innerText()).includes("Charlie Rowan") && (await compare.locator(".c-head").innerText()).includes("Jack Spong"),
    "Charlie Rowan side by side with Jack Spong");
  expect(pairs.length === 7 && pairs.every((p) => /\d+ \d+$/.test(p)), "seven stats, each with both percentiles");
  expect(page.url().endsWith("#slot-DML"), "no page change: still #slot-DML");
  saw(await compare.locator(".verdict").innerText());
  await shot("slot-DML-compare-Charlie-Rowan");

  step("Pick the same row from the keyboard: Tab to Prince Mancinelli's row and press Enter.");
  await page.locator("li.d-row[data-pick]", { hasText: "Prince Mancinelli" }).focus();
  await page.keyboard.press("Enter");
  expect((await compare.locator(".c-head").innerText()).includes("Prince Mancinelli"), "Enter on a row fills Compare");

  step("Open the target: pick his name.");
  await page.locator("section.compare").getByRole("link", { name: "Prince Mancinelli" }).click();
  await page.getByRole("heading", { name: "The stats behind his fit" }).waitFor();
  saw(await text(page.locator(".who-line")));
  const stats = await page.locator(".p-rows li").evaluateAll((all) => all.map((li) => li.innerText.replace(/\n/g, " ")));
  stats.slice(0, 3).forEach((s) => saw(`stat (his, percentile, yours, weight): ${s}`));
  expect((await page.locator(".lede").innerText()).includes("The line marks Jack Spong, your best there."), "his percentiles are marked against Jack Spong");
  await shot("player-Prince-Mancinelli");

  step("Rail: Slots opens the slot last looked at.");
  await page.getByRole("link", { name: "Slots" }).click();
  await page.getByRole("heading", { name: "Depth chart" }).waitFor();
  expect(page.url().endsWith("#slot-DML"), "Slots went back to DML");

  step("The slot nobody plays: pick the WBR tab.");
  await page.getByRole("navigation", { name: "Slots" }).getByRole("link", { name: /WBR/ }).click();
  await page.getByText("Nobody plays here").first().waitFor();
  saw(await text(page.locator(".lede")));
  saw(await text(page.locator("section.compare .c-head")));
  expect((await page.locator(".lede").innerText()).includes("With so few, the score says little."), "a pool under 5 says the score says little");
  await shot("slot-WBR");

  step("Targets, for the whole squad: every scored target with his gain over your best.");
  await page.getByRole("link", { name: "Targets" }).click();
  await page.getByRole("heading", { name: "Targets", level: 1 }).waitFor();
  saw(await page.locator(".summary").innerText());
  const first = await page.locator(".t-row").first().innerText();
  saw(`first row: ${first.replace(/\n/g, " ")}`);
  expect(first.includes("No cover") && (await page.locator(".t-row").count()) === 14, "14 upgrades in range, the slot with no cover first");
  await page.getByRole("button", { name: "DML", exact: true }).click();
  saw(await page.locator(".summary").innerText());
  expect((await page.locator(".t-row .t-slot").allInnerTexts()).every((c) => c === "DML"), "the DML chip shows DML only");
  await shot("targets-DML");
}
