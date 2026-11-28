// The shot plan for the build skill's shoot-app.mjs: every approved screen and state, against seeded scenes.
//   node <studio>/skills/build/scripts/shoot-app.mjs .agents/studio/work/shots.mjs [screen ...] [--quick]
// The base scene is served by `dev`; the empty and changed scenes get servers of their own, stopped when the shots end.

import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { seed, serveCommand } from "./seed.mjs";

seed("base");
export const dev = serveCommand("base", "{port}");

const freePort = () =>
  new Promise((done) => {
    const server = createServer().listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => done(port));
    });
  });

const started = [];
process.on("exit", () => started.forEach((child) => { try { process.kill(-child.pid, "SIGTERM"); } catch {} }));

async function scene(name) {
  seed(name);
  const port = await freePort();
  const child = spawn(serveCommand(name, port), { shell: true, detached: true, stdio: "ignore" });
  started.push(child);
  const url = `http://127.0.0.1:${port}`;
  for (let i = 0; i < 100; i++) {
    try {
      if ((await fetch(`${url}/stamp`)).ok) return url;
    } catch {}
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error(`The ${name} scene did not start`);
}

export default async ({ base }) => {
  const empty = await scene("empty");
  const changed = await scene("changed");
  // The mockup of Sell shows the two strongest cases ticked.
  const tickTwo = async (page) => {
    const boxes = page.locator(".s-row input[type=checkbox]");
    await boxes.nth(0).check();
    await boxes.nth(1).check();
  };
  return {
    screens: {
      home: { url: "/#home", expect: "Biggest gaps" },
      "home--empty": { url: `${empty}/#home`, expect: "Nothing collected yet" },
      slot: { url: "/#slot-DML", expect: "Depth chart" },
      "slot--nobody": { url: "/#slot-WBR", expect: "Nobody plays here" },
      targets: { url: "/#targets", expect: "in range would improve" },
      sell: { url: "/#sell", expect: "If you sold the ticked players", steps: tickTwo },
      transfers: { url: "/#transfers", expect: "Done deals" },
      player: { url: "/#player-2000135239", expect: "The stats behind his fit" },
      tactic: { url: "/#tactic", expect: "Team instructions" },
      "tactic--changed": { url: `${changed}/#tactic`, expect: "Your tactic changed." },
    },
  };
};
