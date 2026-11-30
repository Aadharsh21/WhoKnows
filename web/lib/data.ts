// Read at build time (server only): the engine's recording, the team, and the benchmark.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Bench, Recording, Scenario } from "./types";

const pub = join(process.cwd(), "public");
const read = <T,>(p: string): T => JSON.parse(readFileSync(join(pub, p), "utf8")) as T;

export function loadData() {
  const recording = read<Recording>("engine/mission.json");
  const scenario = read<Scenario>("engine/scenario.json");
  const bench = read<Bench>("data/bench.json");
  return { recording, scenario, bench };
}
