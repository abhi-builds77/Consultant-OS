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
const preferences = [
  "Use numbered steps",
  "Use short paragraphs",
  "Omit generic filler",
  "Ask for clarification",
] as const;
function shape(text: string) {
  return [
    ...style(text),
    ...(/^1[.)] /m.test(text) ? [preferences[0]] : []),
    ...(text.trim().split(/\n\s*\n/).length >= 4 ? [preferences[1]] : []),
    ...(!/thanks for reaching out|hope this (message|email) finds you well|happy to help/i.test(
      text,
    )
      ? [preferences[2]]
      : []),
    ...(/\?/.test(text) ? [preferences[3]] : []),
  ];
}
export function changes(m: Mail) {
  const before = shape(m.draft),
    after = shape(m.final);
  const out: string[] = after.filter((f) => !before.includes(f));
  if (m.final.length < m.draft.length * 0.72) out.push("Shorter explanation");
  if (m.final.length > m.draft.length * 1.3) out.push("More detail");
  if (
    /policy|exception|unsupported|assum|incorrect|feature|factual|wrong/i.test(
      m.feedback,
    )
  )
    out.push("Verify facts or policy");
  if (norm(m.draft) !== norm(m.final) && !out.length)
    out.push("Reworded explanation");
  return out;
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
        !m.learningTicket &&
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
        shape(m.final).join(", ") +
        " / " +
        m.final.split(/\s+/).length +
        " words",
    );
}
export function applyStyle(s: string, preference: string) {
  if (preference === "Omit generic filler")
    return s.replace(
      /^(Thanks for reaching out|I hope this email finds you well|Happy to help)[!.]?\s*/gim,
      "",
    );
  if (preference === "Ask for clarification" && !s.includes("?"))
    return s.replace(
      /\n(?=Thanks,|Kind regards,|Best regards,)/i,
      "\nWhich step would you like help with?\n\n",
    );
  if (
    preference === "Use numbered steps" ||
    preference === "Use short paragraphs"
  ) {
    const parts = s.split("\n");
    const end = parts.findIndex((t) =>
      /^(Thanks|Best regards|Kind regards),/i.test(t),
    );
    if (end < 2) return s;
    const body = parts
      .slice(1, end)
      .join("\n")
      .trim()
      .split(/\n+|(?<=[.!?])\s+(?=[A-Z])/)
      .filter(Boolean);
    if (!body.length || /^\d+[.)] /.test(body[0])) return s;
    return [
      parts[0],
      preference === "Use numbered steps"
        ? body.map((v, i) => String(i + 1) + ". " + v).join("\n")
        : body.join("\n\n"),
      parts.slice(end).join("\n"),
    ].join("\n\n");
  }
  if (!features.some((x) => x === preference)) return s;
  return /regards/i.test(preference)
    ? s.replace(/^(Thanks|Best regards|Kind regards|Regards)\b/gim, preference)
    : s.replace(/^(Hello|Hi|Thank you)\b/i, preference);
}
export function learn(m: Mail, p: Policy) {
  const corrected = mails().filter(
    (a) =>
      a.key === p.key &&
      a.version === p.version &&
      Boolean(a.draft) &&
      a.status === "sent" &&
      norm(a.draft) !== norm(a.final) &&
      !a.feedback.startsWith("Negative:"),
  );
  const ranked = [...features, ...preferences]
    .map((s) => ({
      s,
      n: corrected.filter(
        (a) => shape(a.final).includes(s) && !shape(a.draft).includes(s),
      ).length,
    }))
    .filter((row) => row.s !== p.guidance)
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
  const fixtures: string[] = JSON.parse(
    readFileSync("evals/style.json", "utf8"),
  );
  const inputs = fixtures.map((t) =>
    t
      .replace("\n", "\nThanks for reaching out. ")
      .replace("\nThanks,", " Review the result.\nThanks,"),
  );
  if (!p.candidate) throw Error("No candidate");
  const score = (pref: string) =>
    inputs.filter((t) =>
      shape(applyStyle(t, pref)).includes(
        p.candidate as (typeof features)[number],
      ),
    ).length;
  const baseline = score(p.guidance),
    improved = score(p.candidate);
  const passed =
    improved > baseline &&
    inputs.every(
      (t) =>
        applyStyle(t, p.candidate).includes(
          t
            .split("\n")[1]
            .replace("Thanks for reaching out. ", "")
            .replace(" Review the result.", ""),
        ) && applyStyle(t, p.candidate).includes("Review the result."),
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
