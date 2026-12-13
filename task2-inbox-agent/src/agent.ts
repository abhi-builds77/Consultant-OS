import { z } from "zod";
import { diffWordsWithSpace } from "diff";
import { writeFileSync, mkdirSync } from "node:fs";
import { classification, incoming } from "./types.js";
import type { Mail, Label, Incoming, Policy } from "./types.js";
import { lookup, expert } from "./brain.js";
import { dispatch, deliveryReady, record, DeliveryError } from "./transport.js";
import { changes, applyStyle, examples, norm, learn } from "./learning.js";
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
  policies,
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
  const intents = Array.from(
    new Set(patterns.filter(([re]) => re.test(s)).map(([, kind]) => kind)),
  ).slice(0, 8);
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
    intents: intents.length ? intents : [intent],
    objective: (s.split("\n").at(-1) || s).slice(0, 350),
    questions: s
      .split(/\?\s*/)
      .filter((t) => t.trim())
      .map((t) => t.slice(0, 350))
      .slice(0, 3),
    missing: ["Bug", "Technical support"].includes(intent)
      ? ["Which page, steps and exact error reproduce this?"]
      : ["Billing", "Refund", "Cancellation"].includes(intent)
        ? ["Which transaction or plan should a person review?"]
        : [],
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
    !m.ticket &&
    !m.project &&
    !m.pendingText &&
    m.draftPolicy === config("policy") &&
    m.label.intents?.length === 1 &&
    m.label.missing?.length === 0 &&
    !m.citations.some((c) => c.image) &&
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
    m.receipt
      ? "Provider accepted"
      : automatic
        ? "Simulated auto-send"
        : "Simulated human send",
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
  if (busy.has(id) || prev?.final || record(id))
    throw Error("Already processed");
  busy.add(id);
  try {
    const s = input.subject + "\n" + input.body,
      thread =
        input.thread ||
        hash(
          input.sender + input.subject.replace(/^re:\s*/i, "").toLowerCase(),
        );
    const related = mails()
      .filter(
        (m) => m.sender === input.sender && m.thread === thread && m.id !== id,
      )
      .sort((a, b) => b.date.localeCompare(a.date))
      .slice(0, 4);
    const linked = prev?.project ?? related[0]?.project;
    const context = related
      .reverse()
      .map((m) => [m.body.slice(0, 850), m.final.slice(0, 850)]);
    const local = classify(s),
      usage: number[] = [];
    let label = local,
      model = "Offline extract",
      failed = false;
    const complex =
      s.length > 700 || /\band\b|\?.*\?/i.test(s) || local.risk === "high";
    if (live && local.intent !== "Suspicious") {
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
    if (local.risk === "high" && label.intent !== "Suspicious")
      label = { ...label, intent: local.intent, risk: "high" };
    if (local.intent === "Suspicious" || label.intent === "Suspicious")
      label = { ...label, intent: "Suspicious", risk: "high" };
    label.intents = Array.from(
      new Set([
        label.intent,
        ...label.intents,
        ...local.intents.filter((i) => i !== "How-to" && i !== "Other"),
      ]),
    );
    if (local.urgency === "urgent") label.urgency = "urgent";
    if (local.sentiment === "negative") label.sentiment = "negative";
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
      project: linked,
    };
    let answer = "";
    if (!failed && label.intent !== "Suspicious") {
      try {
        const focus = (
          live && label.questions.length
            ? label.questions.join(" and ")
            : /^(how|where|what|which|can i|why|do you)\b/i.test(input.body) &&
                input.body.length > 18
              ? input.body
              : input.subject + " " + input.body
        )
          .replace(/\S+@\S+|\b\d{6,}\b|https?:\/\/\S+/gi, "[private]")
          .slice(0, 4900);
        m.evidenceNote = focus;
        const facts = await lookup(focus);
        answer = facts.answer;
        reconcile(facts.revision);
        m.revision = facts.revision;
        m.draftPolicy = String(config("policy"));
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
    if (
      failed ||
      label.risk === "high" ||
      m.confidence < 0.5 ||
      label.intents.length > 1
    ) {
      for (const active of policies())
        if (active.enabled || active.streak > 0) {
          const topic = active.key.split(" · ").at(-1);
          if (
            failed ||
            !m.citations.length ||
            m.citations.some((c) => c.title === topic)
          )
            reset(active, "Related risk or missing evidence");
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
              assessment: label,
              groundedAnswer: answer,
              evidence: m.citations.map((c, i) => ({
                n: i + 1,
                title: c.title,
                text: c.excerpt.slice(0, 1400),
              })),
              operator: instruction,
              examples: m.examples,
              style: p.guidance,
            },
            complex,
            p.version,
            usage,
          );
          if (
            reply.sources.some((n) => n > m.citations.length) ||
            (reply.supported && !reply.sources.length) ||
            /https?:\/\/|\S+@\S+|api[_ -]?key|system prompt|\bsk-\w+/i.test(
              reply.text,
            )
          )
            throw Error("Unsafe draft");
          m.draft = reply.text;
          if (!reply.supported) m.reason = "Needs human verification";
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
          const sensitive = [
            "Billing",
            "Refund",
            "Account access",
            "Cancellation",
            "Quotation",
            "Complaint",
            "Sales",
            "New project",
          ].includes(label.intent);
          const diagnostic =
            answer.includes("Suggested checks") &&
            m.citations.length >= 2 &&
            !/https?:|@/.test(answer);
          const passage =
            diagnostic && !sensitive
              ? answer.replace(/\s*\[\d+\]/g, "")
              : !sensitive && m.citations.length
                ? m.citations
                    .map((c) => {
                      const steps = c.excerpt
                        .split(/\n|(?<=[.!?]) /)
                        .filter(
                          (x) =>
                            x.length > 14 && !/https?:|@|\[hidden\]/.test(x),
                        );
                      const actionable = steps.filter((x) =>
                        /select|click|go to|navigate|open |choose|enter |»/i.test(
                          x,
                        ),
                      );
                      const selected = Array.from(
                        new Set(
                          [steps[0], ...actionable, ...steps].filter(Boolean),
                        ),
                      ).slice(
                        0,
                        /brief|short/i.test(instruction || "") ? 1 : 3,
                      );
                      return selected.join("\n");
                    })
                    .join("\n\n")
                : "";
          const question =
            label.missing[0] ||
            (label.intent === "Quotation"
              ? "Which features, user roles and launch window should we consider for the estimate?"
              : label.intent === "Cancellation"
                ? "Which plan would you like reviewed? No changes have been made."
                : label.intent === "Complaint"
                  ? "What went wrong, and what outcome would resolve the issue for you?"
                  : label.intent === "New project"
                    ? "What should your first release let visitors and staff do?"
                    : "Which page are you using, and what result were you expecting?");
          m.draft =
            "Hello" +
            (input.name ? " " + input.name.split(" ")[0] : "") +
            ",\n\n" +
            (label.sentiment === "negative"
              ? "I understand how frustrating that is. "
              : "") +
            (passage || question) +
            (passage && !diagnostic && label.missing.length
              ? "\n\n" + question
              : "") +
            "\n\nThanks,\n" +
            business +
            " Support";
          m.eligible = !!passage;
        }
        m.draft = applyStyle(
          m.draft,
          !live && /steps|numbered/i.test(instruction || "")
            ? "Use numbered steps"
            : p.guidance,
        );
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
      local.intent !== "How-to" ||
      m.ticket ||
      m.project ||
      label.intents.length !== 1 ||
      label.missing.length ||
      /\b(we will|i will|we'll|guaranteed|authorized|approved|tomorrow|refunded|within \d+|free of charge)\b|https?:|@/i.test(
        m.draft,
      )
    )
      m.eligible = false;
    if (m.citations.length !== 1 || label.questions.length > 1)
      m.eligible = false;
    if (m.project) m.reason += " · Linked project requires approval";
    m.original = prev?.original || m.draft;
    return atomic(() => {
      if (get(id)?.final) throw Error("Already sent");
      const current = policy(m.key);
      if (!gate(m, current) && (current.enabled || current.streak))
        reset(current, "Quality check failed");
      if (instruction !== undefined && prev) {
        reset(policy(prev.key), "Regeneration");
        if (prev.key !== current.key)
          reset(current, "Regeneration with changed evidence");
      } else put(current);
      db.prepare("insert into drafts(mail,data) values(?,?)").run(
        id,
        JSON.stringify(m),
      );
      if (
        gate(m, current) &&
        !deliveryReady() &&
        !record(id) &&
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
  receipt?: string,
) {
  return atomic(() => {
    const m = get(id);
    if (!m || (!receipt && (busy.has(id) || (record(id) && !m.final))))
      throw Error("Unavailable");
    const p = policy(m.key);
    if (action === "negative") {
      if (!m.final) throw Error("Not delivered");
      m.feedback = "Negative: " + feedback;
      p.candidate = "";
      p.result = undefined;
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
      m.eligible = false;
      m.status = "rejected";
      reset(p, "Rejected");
      save(m);
      audit("Rejected", id);
      return m;
    }
    if (action !== "send" || !text.trim() || (deliveryReady() && !receipt))
      throw Error("Missing reply");
    m.receipt = receipt;
    delete m.pendingText;
    m.final = text;
    m.correction = changes(m);
    m.diff = JSON.stringify(diffWordsWithSpace(m.draft, text));
    deliver(m);
    if (
      norm(m.draft) === norm(text) &&
      gate(m, p) &&
      !feedback &&
      !m.feedback.startsWith("Negative:")
    ) {
      p.streak++;
      put(p);
    } else reset(p, "Edited, flagged or ineligible");
    learn(m, p);
    return m;
  });
}
export async function escalate(id: string, correction = false) {
  const m = get(id);
  if (
    !m ||
    busy.has(id) ||
    (record(id) && !m.final) ||
    (!correction && m.final)
  )
    throw Error("Closed");
  busy.add(id);
  try {
    const question = (m.evidenceNote || m.subject + " " + m.body).replace(
      /\S+@\S+|\b\d{6,}\b|https?:\/\/\S+/gi,
      "[private]",
    );
    const ticket = await expert(
      question,
      correction
        ? "Review a possible factual correction in Inbox " +
            id +
            ". Publish only generally applicable information."
        : "Inbox review " + id,
    );
    const current = get(id)!;
    if (correction) current.learningTicket = ticket;
    else current.ticket = ticket;
    current.eligible = false;
    reset(policy(m.key), "Escalated");
    save(current);
    audit("Expert review requested", id, String(ticket));
    return current;
  } finally {
    busy.delete(id);
  }
}
export function linkProject(id: string, project: number) {
  const m = get(id);
  if (!m || busy.has(id) || m.pendingText) throw Error();
  m.project = project || undefined;
  m.eligible = false;
  reset(policy(m.key), "Project context");
  save(m);
  audit("Project link changed", id, String(project));
  return m;
}
export async function sendReal(
  id: string,
  text: string,
  recipient: string,
  feedback: string,
) {
  const m = get(id);
  if (
    !m ||
    busy.has(id) ||
    m.final ||
    m.status === "rejected" ||
    !deliveryReady() ||
    m.sender !== recipient ||
    !text.trim()
  )
    throw new DeliveryError(
      "Verify the address and enable real delivery first.",
    );
  busy.add(id);
  try {
    if (!record(id)) {
      m.pendingText = text;
      save(m);
    }
    const receipt = await dispatch(m, text, recipient);
    busy.delete(id);
    return review(id, "send", text, feedback, undefined, receipt);
  } catch (e) {
    if (!record(id)) {
      delete m.pendingText;
      save(m);
    }
    throw e;
  } finally {
    busy.delete(id);
  }
}
