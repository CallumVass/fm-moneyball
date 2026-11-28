#!/usr/bin/env node
// Launch, check, drive and stop the Moneyball page for verification. Run from the project folder.
//
//   node .claude/skills/verify/scripts/control.mjs launch <scene>    seed the scene fresh and serve it on a free port
//   node .claude/skills/verify/scripts/control.mjs doctor <scene>    is the instance ours, up, and serving that scene?
//   node .claude/skills/verify/scripts/control.mjs drive <journey>   launch its scene, drive it in Chromium, keep evidence
//   node .claude/skills/verify/scripts/control.mjs stop [scene]      stop what launch started (every scene if none named)
//
// Scenes come from .agents/studio/work/seed.mjs (base, empty, changed, live). Instances are recorded in
// .agents/studio/work/verify/<scene>.json; only those process ids are ever stopped. Evidence goes to
// .agents/studio/evidence/<journey>/ and is never removed by stop.

import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { createServer } from "node:net";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../../../..");
const runs = join(root, ".agents/studio/work/verify");
const { seed, serveCommand, scenesDir } = await import(pathToFileURL(join(root, ".agents/studio/work/seed.mjs")).href);

const freePort = () =>
  new Promise((done) => {
    const server = createServer().listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => done(port));
    });
  });
const alive = (pid) => {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
};
const record = (scene) => join(runs, `${scene}.json`);

export async function launch(scene) {
  await stop(scene);
  seed(scene);
  const port = await freePort();
  mkdirSync(runs, { recursive: true });
  const child = spawn(serveCommand(scene, port), { shell: true, cwd: root, detached: true, stdio: "ignore" });
  child.unref();
  const url = `http://127.0.0.1:${port}`;
  writeFileSync(record(scene), JSON.stringify({ scene, pid: child.pid, port, url }, null, 2));
  // Ready means the page's data answers: either the scored data or the "nothing collected" state.
  for (let i = 0; i < 150; i++) {
    try {
      const data = await (await fetch(`${url}/data.json?min=45`)).json();
      if (data.tactic || data.empty) return { scene, pid: child.pid, url };
    } catch {}
    await new Promise((r) => setTimeout(r, 100));
  }
  await stop(scene);
  throw new Error(`The ${scene} scene did not start on ${url}`);
}

export async function doctor(scene) {
  if (!existsSync(record(scene))) return { ok: false, why: `No instance of ${scene} was launched by this skill.` };
  const run = JSON.parse(readFileSync(record(scene), "utf8"));
  if (!alive(run.pid)) return { ok: false, why: `Process ${run.pid} is gone.`, ...run };
  // The process group leader is the shell; its python child carries the scene's folder on its command line.
  const owns = readdirSync("/proc").filter((d) => /^\d+$/.test(d)).some((pid) => {
    try {
      const cmd = readFileSync(`/proc/${pid}/cmdline`, "utf8").replaceAll("\0", " ");
      return cmd.includes(`serve --port ${run.port}`) && cmd.includes(join(scenesDir, scene, "exports"));
    } catch {
      return false;
    }
  });
  if (!owns) return { ok: false, why: `Nothing serving ${scene} on port ${run.port}.`, ...run };
  try {
    const data = await (await fetch(`${run.url}/data.json?min=45`)).json();
    return { ok: true, ...run, state: data.empty ? "nothing collected" : `${data.tactic.name}, ${data.squad.length} squad, last export ${data.lastExport}` };
  } catch (e) {
    return { ok: false, why: `The page's data does not answer: ${e.message}`, ...run };
  }
}

export async function stop(scene) {
  const scenes = scene ? [scene] : existsSync(runs) ? readdirSync(runs).filter((f) => f.endsWith(".json")).map((f) => f.slice(0, -5)) : [];
  for (const name of scenes) {
    if (!existsSync(record(name))) continue;
    const { pid } = JSON.parse(readFileSync(record(name), "utf8"));
    try {
      process.kill(-pid, "SIGTERM"); // the process group launch started, nothing else
    } catch {}
    rmSync(record(name), { force: true });
  }
  return { stopped: scenes };
}

async function chromium() {
  for (const place of [join(root, "package.json"), join(homedir(), ".agents/skills/ui-lead/scripts/package.json")]) {
    try {
      const mod = await import(pathToFileURL(createRequire(place).resolve("playwright")).href);
      return mod.chromium ?? mod.default.chromium;
    } catch {}
  }
  throw new Error("Playwright isn't installed: run npm install in ~/.agents/skills/ui-lead/scripts.");
}

/** Drives one journey as its user and keeps the evidence: shots, a transcript, and a recording of the screen. */
export async function drive(journey) {
  const script = join(here, "../drives", `${journey}.mjs`);
  if (!existsSync(script)) throw new Error(`No drive for ${journey}. Drives: ${readdirSync(join(here, "../drives")).join(", ")}`);
  const steps = await import(pathToFileURL(script).href);
  const evidence = join(root, ".agents/studio/evidence", journey);
  rmSync(evidence, { recursive: true, force: true });
  mkdirSync(evidence, { recursive: true });
  const lines = [`# ${journey}`, "", `Driven ${new Date().toISOString()} against the "${steps.scene}" scene, in Chromium at ${steps.width ?? 1440} wide.`, ""];
  const browserType = await chromium();
  const { url } = await launch(steps.scene);
  lines.push(`Server: ${url} (${serveCommand(steps.scene, "<port>")})`, "");
  const browser = await browserType.launch().catch(async (e) => { await stop(steps.scene); throw e; });
  const context = await browser.newContext({
    viewport: { width: steps.width ?? 1440, height: 900 },
    locale: "en-GB",
    timezoneId: "Europe/London",
    recordVideo: { dir: evidence, size: { width: steps.width ?? 1440, height: 900 } },
  });
  const page = await context.newPage();
  let shot = 0;
  let failed = null;
  const ctx = {
    url,
    scene: join(scenesDir, steps.scene),
    page,
    step: (text) => lines.push(`- ${text}`),
    saw: (text) => lines.push(`  - saw: ${text}`),
    shot: async (name, options = {}) => {
      const file = `${String(++shot).padStart(2, "0")}-${name}.png`;
      await page.screenshot({ path: join(evidence, file), fullPage: options.full ?? false });
      lines.push(`  - shot: ${file}`);
    },
    expect: (ok, what) => {
      lines.push(`  - ${ok ? "ok" : "FAILED"}: ${what}`);
      if (!ok) throw new Error(what);
    },
  };
  try {
    await steps.default(ctx);
  } catch (e) {
    failed = e;
    lines.push("", `FAILED: ${e.message}`);
    await page.screenshot({ path: join(evidence, "failure.png"), fullPage: true }).catch(() => {});
  }
  const video = page.video();
  await context.close();
  await browser.close();
  if (video) renameSync(await video.path(), join(evidence, "recording.webm"));
  await stop(steps.scene);
  lines.push("", failed ? "Result: FAILED" : "Result: passed, every done line seen in the running app.");
  writeFileSync(join(evidence, "transcript.md"), lines.join("\n") + "\n");
  return { journey, passed: !failed, evidence, error: failed?.message };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const [command, arg] = process.argv.slice(2);
  const commands = { launch, doctor, drive, stop };
  if (!commands[command]) {
    console.error("usage: control.mjs launch <scene> | doctor <scene> | drive <journey> | stop [scene]");
    process.exit(2);
  }
  try {
    const result = await commands[command](arg);
    console.log(JSON.stringify(result));
    if (result && (result.ok === false || result.passed === false)) process.exit(1);
  } catch (e) {
    console.error(e.message);
    process.exit(1);
  }
}
