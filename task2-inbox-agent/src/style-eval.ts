import { mkdtempSync, writeFileSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
process.env.STATE_DIR = mkdtempSync(tmpdir() + "/style-");
const { applyStyle, regression } = await import("./learning.js");
const { policy } = await import("./store.js");
const p = policy("isolated regression");
p.candidate = "Hi";
regression(p);
const inputs: string[] = JSON.parse(readFileSync("evals/style.json", "utf8"));
const outputs = inputs.map((input) => ({
  input,
  expected: "Hi",
  baseline: applyStyle(input, p.guidance),
  candidate: applyStyle(input, p.candidate),
}));
writeFileSync(
  "../results/style.json",
  JSON.stringify({ summary: p.result, outputs }, null, 2),
);
console.log(p.result);
