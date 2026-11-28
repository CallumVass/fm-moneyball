#!/usr/bin/env node
// Builds the scenes the shots and drives run against, fresh each time, from the fixture in fixtures/base
// (a copy of the game's export run of 18 Nov 2026, 09:39 to 09:40, and the profiles drafted for it).
//
//   node .agents/studio/work/seed.mjs [scene ...]        default: every scene
//
// Each scene is .agents/studio/work/scenes/<scene>/{exports,data}, served with
//   python3 -m analysis --exports <scene>/exports --data <scene>/data serve --port <port> --min-minutes 45
//
//   base     the mockups' data. WBR has nobody in the squad who can play it (slot--nobody).
//   empty    nothing collected: no exports, no profiles (home--empty).
//   changed  the tactic as exported after DML's role with the ball was changed to Deep-Lying Playmaker,
//            while its profile still describes a Defensive Midfielder (tactic--changed).
//   live     the base data, for a drive that drops a newer export into its folder while the page is open.
//
// The live exports folder of the game is never touched.

import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../../..");
const fixture = join(root, "fixtures/base");
export const scenesDir = join(here, "scenes");

const SCENES = {
  base: () => {},
  live: () => {},
  empty: (dir) => {
    rmSync(join(dir, "exports"), { recursive: true, force: true });
    rmSync(join(dir, "data"), { recursive: true, force: true });
    mkdirSync(join(dir, "exports"), { recursive: true });
    mkdirSync(join(dir, "data"), { recursive: true });
  },
  changed: (dir) => {
    // The newest snapshot of the pitch is the one the tactic is read from.
    const file = join(dir, "exports/20261118-094012-Tactic.json");
    const snapshot = JSON.parse(readFileSync(file, "utf8").replace(/^﻿/, ""));
    snapshot.slots.find((slot) => slot.slot === "DML").inPossessionRole = "DLP";
    writeFileSync(file, JSON.stringify(snapshot, null, 2));
  },
};

export function seed(name) {
  if (!SCENES[name]) throw new Error(`No scene called ${name}. Scenes: ${Object.keys(SCENES).join(", ")}`);
  const dir = join(scenesDir, name);
  rmSync(dir, { recursive: true, force: true });
  mkdirSync(join(dir, "data"), { recursive: true });
  cpSync(join(fixture, "exports"), join(dir, "exports"), { recursive: true });
  cpSync(join(fixture, "data/profiles.json"), join(dir, "data/profiles.json"));
  SCENES[name](dir);
  return { exports: join(dir, "exports"), data: join(dir, "data") };
}

/** The command that serves a scene on a port. */
export const serveCommand = (name, port) =>
  `python3 -m analysis --exports ${join(scenesDir, name, "exports")} --data ${join(scenesDir, name, "data")} serve --port ${port} --min-minutes 45 --no-redraft`;

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const names = process.argv.slice(2);
  for (const name of names.length ? names : Object.keys(SCENES)) {
    seed(name);
    console.log(`seeded ${name}`);
  }
}
