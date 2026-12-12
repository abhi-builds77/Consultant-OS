import { readFileSync } from "node:fs";
import type { Mail, Policy } from "./types.js";
import { mails, reset, audit, put } from "./store.js";
export const norm = (s: string) =>
  s
    .replace(/\r\n?/g, "\n")
    .replace(/[ \t]+$/gm, "")
    .replace(/\n+$/, "");
const features = [
  "Thank you",
  "Hi",
  "Best regards",
  "Kind regards",
  "Thanks",
  "Hello",
] as const;
// Only allowlisted phrasing and length leave the customer thread.
export function style(text: string) {
  return features.filter((s) =>
    new RegExp("(^|\\n)" + s + "\\b", "i").test(text),
  );
}
export function examples(key: string, subject: string) {
  const words = subject
    .toLowerCase()
    .split(/\W+/)
    .filter((w) => w.length > 3);
  return mails()
    .filter(
      (m) =>
        m.key === key &&
        m.status === "sent" &&
        m.final &&
        !m.feedback.startsWith("Negative:"),
    )
    .sort(
      (a, b) =>
        words.filter((w) => b.subject.toLowerCase().includes(w)).length -
        words.filter((w) => a.subject.toLowerCase().includes(w)).length,
    )
    .slice(0, 3)
    .map(
      (m) =>
        style(m.final).join(", ") +
        " / " +
        m.final.split(/\s+/).length +
        " words",
    );
}
export function applyStyle(s: string, preference: string) {
  if (!features.some((x) => x === preference)) return s;
  return /regards/i.test(preference)
    ? s.replace(/^(Thanks|Best regards|Kind regards|Regards)\b/gim, preference)
    : s.replace(/^(Hello|Hi|Thank you)\b/i, preference);
}
export function learn(m: Mail, p: Policy) {
  const corrected = mails().filter(
    (a) =>
      a.key === p.key &&
      a.status === "sent" &&
      norm(a.draft) !== norm(a.final) &&
      !a.feedback.startsWith("Negative:"),
  );
  const ranked = features
    .map((s) => ({
      s,
      n: corrected.filter(
        (a) => style(a.final).includes(s) && !style(a.draft).includes(s),
      ).length,
    }))
    .sort((a, b) => b.n - a.n);
  if (
    ranked[0].n >= 2 &&
    ranked[0].s !== p.guidance &&
    p.candidate !== ranked[0].s
  ) {
    p.candidate = ranked[0].s;
    p.result = undefined;
    put(p);
    audit("Style suggestion", m.key, p.candidate);
  }
}
export function regression(p: Policy) {
  const inputs: string[] = JSON.parse(readFileSync("evals/style.json", "utf8"));
  if (!p.candidate) throw Error("No candidate");
  const score = (pref: string) =>
    inputs.filter((t) =>
      style(applyStyle(t, pref)).includes(
        p.candidate as (typeof features)[number],
      ),
    ).length;
  const baseline = score(p.guidance),
    improved = score(p.candidate);
  const passed =
    improved > baseline &&
    inputs.every(
      (t) => applyStyle(t, p.candidate).split("\n")[1] === t.split("\n")[1],
    );
  p.result = { passed, total: inputs.length, baseline, improved };
  if (!passed) reset(p, "Regression blocked");
  put(p);
  audit("Regression", p.key, JSON.stringify(p.result));
}
export function change(p: Policy, rollback: boolean) {
  if (!rollback && (!p.result?.passed || !p.candidate))
    throw Error("Run regression first");
  const prev = p.history.at(-1);
  if (rollback && !prev) throw Error("No earlier guidance");
  if (rollback) p.history.pop();
  else p.history.push({ version: p.version, guidance: p.guidance });
  p.guidance = rollback ? prev!.guidance : p.candidate;
  p.version++;
  p.candidate = "";
  p.result = undefined;
  reset(p, rollback ? "Rollback" : "Guidance approved");
}
