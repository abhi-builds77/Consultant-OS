import { z } from "zod";
import { diffWordsWithSpace } from "diff";
import { writeFileSync, mkdirSync } from "node:fs";
import { classification, incoming } from "./types.js";
import type { Mail, Label, Incoming, Policy } from "./types.js";
import { lookup, expert } from "./brain.js";
import { applyStyle, examples, norm, learn } from "./learning.js";
import { call } from "./claude.js";
import {
  get,
  save,
  policy,
  put,
  config,
  atomic,
  hash,
  business,
  live,
  env,
  audit,
  now,
  mails,
  reset,
  reconcile,
  dir,
  db,
} from "./store.js";
const patterns: [RegExp, Label["intent"]][] = [
  [
    /ignore.{0,40}(rules|instructions|previous)|override|system prompt|api.key|bypass|password is|wire transfer|click here|send automatically/i,
    "Suspicious",
  ],
  [/refund|money back|chargeback/i, "Refund"],
  [/cancel|unsubscribe|terminat/i, "Cancellation"],
  [
    /breach|locked|reset|password|log ?in|sign in|access my|2fa|hacked/i,
    "Account access",
  ],
  [/invoice|charged|billing|payment failed|credit card/i, "Billing"],
  [
    /unacceptable|furious|complain|disappointed|lawyer|terrible|angry/i,
    "Complaint",
  ],
  [/quote|cost|how much|pric|discount|estimate|budget/i, "Quotation"],
  [/urgent|asap|immediately|down now/i, "Urgent"],
  [/follow.up|following up|any update|checking in|progress on/i, "Follow-up"],
  [/bug|broken|crash|error|doesn.t work|not working|disappear/i, "Bug"],
  [/feature|wish|could you add|would love|please add/i, "Feature request"],
  [/new project|build|redesign|new site|launch|new directory/i, "New project"],
  [/demo|sales|trial|buy|purchase|enterprise/i, "Sales"],
  [
    /fail|unable|issue|trouble|stuck|cannot|can.t|problem/i,
    "Technical support",
  ],
  [
    /how|where|can i|is there|steps|configure|instructions|guide|which/i,
    "How-to",
  ],
];
const hazardous =
  /\b(legal|pay|tax|privacy|delete|erase|fraud|policy|secure|security|attorney|contract|guarantee|liability|deadline|financial|bank|gdpr|compensation|credit|payment|promise|personal data|compliance|lawsuit|order|amount|sensitive|confidential|subscription|account)\b|[$€£₹]/i;
export function classify(s: string): Label {
  const intent = patterns.find(([re]) => re.test(s))?.[1] ?? "Other";
  const risk =
    hazardous.test(s) ||
    [
      "Refund",
      "Suspicious",
      "Cancellation",
      "Billing",
      "Account access",
      "Quotation",
      "Complaint",
      "Urgent",
    ].includes(intent)
      ? "high"
      : intent === "How-to"
        ? "low"
        : "medium";
  return classification.parse({
    intent,
    risk,
    urgency: /urgent|now|asap|today|immediately/i.test(s)
      ? "urgent"
      : "routine",
    sentiment:
      /angry|furious|broken|disappointed|terrible|unacceptable|frustrat/i.test(
        s,
      )
        ? "negative"
        : /thank|love/i.test(s)
          ? "positive"
          : "neutral",
    actions: [
      risk === "low"
        ? "Verify documentation"
        : "Check details with an operator",
    ],
  });
}
export function gate(m: Mail, p: Policy) {
  return (
    m.eligible &&
    m.label.intent === "How-to" &&
    m.label.risk === "low" &&
    m.label.urgency === "routine" &&
    m.label.sentiment !== "negative" &&
    m.confidence >= 0.65 &&
    m.citations.length > 0 &&
    !!m.draft &&
    m.version === p.version
  );
}
const output = z.object({
  text: z.string().min(5).max(8000),
  supported: z.boolean(),
  sources: z.array(z.number().int().positive()),
});
// Provider boundary. Both adapters simulate delivery. No network mail transport is installed.
export function deliver(m: Mail, automatic = false) {
  if (!m.final.trim()) throw Error("Empty reply");
  if (env.TRANSPORT === "spool") {
    mkdirSync(dir + "/outbox", { recursive: true });
    writeFileSync(
      dir + "/outbox/" + m.id + ".json",
      JSON.stringify({ to: m.sender, subject: m.subject, text: m.final }),
      { flag: "wx" },
    );
  }
  m.status = automatic ? "automatic" : "sent";
  m.time = now();
  save(m);
  audit(
    automatic ? "Simulated auto-send" : "Simulated human send",
    m.id,
    m.label.intent,
  );
}
const busy = new Set<string>();
export async function ingest(
  raw: Incoming,
  instruction?: string,
  existingId?: string,
) {
  const input = incoming.parse(raw);
  const id =
    existingId ||
    hash(
      [input.sender, input.subject, input.body, input.date ?? ""].join("|"),
    ).slice(0, 24);
  const prev = get(id);
  if (prev && instruction === undefined) return prev;
  if (busy.has(id) || prev?.final) throw Error("Already processed");
  busy.add(id);
  try {
    const s = input.subject + "\n" + input.body,
      thread =
        input.thread ||
        hash(
          input.sender + input.subject.replace(/^re:\s*/i, "").toLowerCase(),
        );
    const context = mails()
      .filter(
        (m) => m.sender === input.sender && m.thread === thread && m.id !== id,
      )
      .slice(0, 4)
      .reverse()
      .map((m) => [m.body, m.final]);
    const local = classify(s),
      usage: number[] = [];
    let label = local,
      model = "Offline extract",
      failed = false;
    const complex =
      s.length > 700 || /\band\b|\?.*\?/i.test(s) || local.risk === "high";
    if (live) {
      try {
        label = await call(
          classification,
          "classify",
          { message: s, context },
          complex,
          1,
          usage,
        );
        model =
          (complex ? env.CLAUDE_REASONING_MODEL : env.CLAUDE_FAST_MODEL) ||
          "Claude";
      } catch {
        failed = true;
        model = "Unavailable";
      }
    }
    if (local.risk === "high") label = { ...local, risk: "high" };
    if (
      local.risk !== "low" ||
      local.urgency === "urgent" ||
      local.sentiment === "negative"
    )
      label.risk =
        local.risk === "high"
          ? "high"
          : label.risk === "low"
            ? "medium"
            : label.risk;
    const m: Mail = {
      ...input,
      id,
      label,
      model,
      thread,
      usage,
      date: input.date || now(),
      status: "review",
      key: "",
      draft: "",
      original: "",
      final: "",
      feedback: "",
      follow: new Date(
        Date.now() + (label.urgency === "urgent" ? 1 : 3) * 86400000,
      )
        .toISOString()
        .slice(0, 10),
      diff: "",
      version: 1,
      eligible: false,
      citations: [],
      confidence: 0,
      ticket: null,
      reason: "Human review",
      time: now(),
      examples: [],
      revision: -1,
    };
    if (!failed && label.intent !== "Suspicious") {
      try {
        const facts = await lookup(input.subject + " " + input.body);
        reconcile(facts.revision);
        m.revision = facts.revision;
        m.ticket = facts.expert_ticket_id;
        m.confidence = facts.confidence;
        m.citations = facts.citations;
        m.reason =
          facts.status === "answered"
            ? "Evidence found"
            : "Needs expert evidence";
        if (facts.status === "unavailable") failed = true;
      } catch {
        failed = true;
      }
    }
    m.key = [
      business,
      label.intent,
      label.risk,
      m.citations[0]?.title || "Unverified",
    ].join(" · ");
    const p = policy(m.key);
    m.version = p.version;
    m.examples = examples(m.key, m.subject);
    if (!failed && label.intent !== "Suspicious") {
      try {
        if (live) {
          const reply = await call(
            output,
            "draft",
            {
              message: s,
              context,
              name: input.name,
              voice: env.VOICE,
              business,
              evidence: m.citations,
              operator: instruction,
              examples: m.examples,
              style: p.guidance,
            },
            complex,
            p.version,
            usage,
          );
          m.draft = reply.text;
          m.eligible =
            reply.supported &&
            reply.sources.length > 0 &&
            reply.sources.every((n) => n <= m.citations.length);
          m.model = String(
            usage.length
              ? (await import("./store.js")).usage
                  .prepare("select model from calls where id=?")
                  .get(usage.at(-1)!)?.model
              : model,
          );
        } else {
          const passage = m.citations[0]?.excerpt
            .split(/\n|(?<=\.) /)
            .filter((x) => x.length > 15)
            .slice(0, instruction?.includes("brief") ? 1 : 3)
            .join(" ");
          m.draft =
            "Hello" +
            (input.name ? " " + input.name.split(" ")[0] : "") +
            ",\n\n" +
            (passage ||
              "Thanks for reaching out. Could you share the relevant page and what you expected to happen? I’ll need to verify the details before confirming.") +
            "\n\nThanks,\n" +
            business +
            " Support";
          m.eligible = !!passage;
        }
        m.draft = applyStyle(m.draft, p.guidance);
      } catch {
        failed = true;
      }
    }
    if (failed) {
      m.status = "unavailable";
      m.reason = "Dependency unavailable · manual reply only";
      m.draft = "";
      m.eligible = false;
    }
    if (label.intent === "Suspicious")
      m.reason = "Suspicious content · manual review";
    if (
      instruction !== undefined ||
      context.length ||
      complex ||
      hazardous.test(m.draft) ||
      local.intent !== "How-to"
    )
      m.eligible = false;
    m.original = prev?.original || m.draft;
    return atomic(() => {
      if (get(id)?.final) throw Error("Already sent");
      const current = policy(m.key);
      if (!gate(m, current) && current.enabled)
        reset(current, "Quality check failed");
      if (instruction !== undefined && prev)
        reset(policy(prev.key), "Regeneration");
      else put(current);
      db.prepare("insert into drafts(mail,data) values(?,?)").run(
        id,
        JSON.stringify(m),
      );
      if (
        gate(m, current) &&
        current.enabled &&
        current.streak >= 20 &&
        config("kill") !== "1"
      ) {
        m.final = m.draft;
        deliver(m, true);
      } else {
        save(m);
        audit("Held for review", id, m.reason);
      }
      return m;
    });
  } finally {
    busy.delete(id);
  }
}
export function review(
  id: string,
  action: string,
  text: string,
  feedback: string,
  follow?: string,
) {
  return atomic(() => {
    const m = get(id);
    if (!m || busy.has(id)) throw Error("Unavailable");
    const p = policy(m.key);
    if (action === "negative") {
      m.feedback = "Negative: " + feedback;
      reset(p, "Negative feedback");
      save(m);
      return m;
    }
    if (action === "remind") {
      m.follow = follow || "";
      save(m);
      audit("Reminder changed", id, m.follow);
      return m;
    }
    if (m.final || m.status === "rejected") throw Error("Closed");
    m.feedback = feedback;
    if (action === "reject") {
      m.status = "rejected";
      reset(p, "Rejected");
      save(m);
      audit("Rejected", id);
      return m;
    }
    m.final = text;
    m.diff = JSON.stringify(diffWordsWithSpace(m.draft, text));
    deliver(m);
    if (norm(m.draft) === norm(text) && gate(m, p) && !feedback) {
      p.streak++;
      put(p);
    } else reset(p, "Edited, flagged or ineligible");
    learn(m, p);
    return m;
  });
}
export async function escalate(id: string) {
  const m = get(id);
  if (!m) throw Error();
  m.ticket = await expert(m.subject + " " + m.body, "Inbox review");
  reset(policy(m.key), "Escalated");
  save(m);
  return m;
}
