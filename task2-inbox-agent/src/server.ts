import express from "express";
import rateLimit from "express-rate-limit";
import helmet from "helmet";
import { readFileSync, existsSync } from "node:fs";
import { z } from "zod";
import { parse } from "csv-parse/sync";
import { timingSafeEqual } from "node:crypto";
import { brain, read } from "./brain.js";
import { ingest, review, escalate } from "./agent.js";
import { change, regression } from "./learning.js";
import { incoming } from "./types.js";
import {
  audit,
  config,
  env,
  live,
  business,
  set,
  events,
  mails,
  policies,
  usage,
  get,
  policy,
  put,
  reset,
  reconcile,
  hash,
} from "./store.js";
const app = express(),
  studio = env.STUDIO_URL || "http://127.0.0.1:8103";
if (live && !env.ADMIN_PIN) throw Error("Set ADMIN_PIN in live mode");
app.use(
  helmet({
    contentSecurityPolicy: {
      directives: { "upgrade-insecure-requests": null },
    },
    strictTransportSecurity: false,
  }),
);
app.get("/health", (_, res) => res.json({ status: "ok", service: "inbox" }));
app.use(
  rateLimit({
    windowMs: 60000,
    limit: 350,
    validate: { xForwardedForHeader: false },
  }),
);
app.use((req, res, next) => {
  if (env.ADMIN_PIN) {
    const provided = Buffer.from(
      (req.headers.authorization || "").split(" ")[1] || "",
      "base64",
    ).toString();
    if (
      !timingSafeEqual(
        Buffer.from(hash(provided)),
        Buffer.from(hash("admin:" + env.ADMIN_PIN)),
      )
    ) {
      res.set("WWW-Authenticate", 'Basic realm="ConsultantOS"').sendStatus(401);
      return;
    }
  }
  if (
    req.method !== "GET" &&
    (req.headers["sec-fetch-site"] === "cross-site" ||
      !req.is("application/json"))
  ) {
    res.sendStatus(403);
    return;
  }
  res.on("finish", () =>
    console.log(
      JSON.stringify({
        event: "http",
        status: res.statusCode,
        method: req.method,
      }),
    ),
  );
  next();
});
app.use(express.json({ limit: "2mb" }));
for (const [base, url] of [
  ["/api/v1", brain],
  ["/studio", studio],
]) {
  app.use(base, async (req, res, next) => {
    if (
      base === "/studio" &&
      !["projects", "versions", "samples"].includes(req.path.split("/")[1])
    )
      return next();
    if (
      !["GET", "POST"].includes(req.method) ||
      !/^\/[\w/.-]*(\?[^#]*)?$/.test(req.path) ||
      req.path.includes("..")
    ) {
      res.sendStatus(400);
      return;
    }
    const r = await fetch(
      url + (base === "/studio" ? req.url : req.originalUrl),
      {
        method: req.method,
        body: req.method === "POST" ? JSON.stringify(req.body) : undefined,
        headers: { "content-type": "application/json" },
        redirect: "error",
        signal: AbortSignal.timeout(360000),
      },
    );
    for (const h of ["content-type", "content-disposition"]) {
      const v = r.headers.get(h);
      if (v) res.set(h, v);
    }
    res.status(r.status).send(Buffer.from(await r.arrayBuffer()));
  });
}
app.get("/api/workspace", async (_, res) => {
  const [stats, projects] = await Promise.all([
    read("knowledge/stats").catch(() => null),
    fetch(studio + "/projects", { signal: AbortSignal.timeout(4000) })
      .then((r) => r.json())
      .catch(() => null),
  ]);
  const current = z.object({ revision: z.number() }).safeParse(stats);
  if (current.success) reconcile(current.data.revision);
  const results = existsSync("../results/offline-summary.json")
    ? JSON.parse(readFileSync("../results/offline-summary.json", "utf8"))
    : null;
  res.json({
    stats,
    projects,
    business,
    live,
    voice: env.VOICE || "Warm and concise",
    models: [
      env.CLAUDE_FAST_MODEL,
      env.CLAUDE_REASONING_MODEL,
      env.CLAUDE_VISION_MODEL,
    ],
    budget: env.MAX_DAILY_COST_USD || 5,
    rate: env.HOURLY_RATE || 90,
    mails: mails(),
    events: events(),
    policies: policies(),
    kill: config("kill") === "1",
    results,
    calls: usage
      .prepare("select * from calls order by id desc limit 100")
      .all(),
    metrics: usage
      .prepare(
        "select count(*) calls,sum(input+output) tokens,sum(case when input is not null then cost end) cost from calls",
      )
      .get(),
  });
});
app.post("/api/mail", async (req, res) => {
  res.json(await ingest(incoming.parse(req.body)));
});
app.post("/api/import", async (req, res) => {
  const b = z
    .object({ csv: z.string().optional(), items: z.array(incoming).optional() })
    .parse(req.body);
  const list = z
    .array(incoming)
    .min(1)
    .max(100)
    .parse(
      b.csv
        ? parse(b.csv, { columns: true, trim: true, skip_empty_lines: true })
        : b.items,
    );
  const ids = [];
  for (const m of list) ids.push((await ingest(m)).id);
  res.json({ count: new Set(ids).size });
});
app.post("/api/mail/:id", async (req, res) => {
  const body = z
    .object({
      action: z.enum([
        "send",
        "reject",
        "negative",
        "regenerate",
        "expert",
        "remind",
      ]),
      text: z.string().max(12000).default(""),
      feedback: z.string().max(500).default(""),
      follow: z.union([z.iso.date(), z.literal("")]).optional(),
    })
    .parse(req.body);
  const id = req.params.id,
    m = get(id);
  if (!m) {
    res.sendStatus(404);
    return;
  }
  if (body.action === "regenerate") {
    res.json(await ingest(m, body.feedback, id));
    return;
  }
  if (body.action === "expert") {
    res.json(await escalate(id));
    return;
  }
  if (body.action === "send") {
    const rev = await read("knowledge/stats")
      .then((d) => z.object({ revision: z.number() }).parse(d).revision)
      .catch(() => -1);
    reconcile(rev);
    if (rev !== m.revision || rev === -1)
      body.feedback = body.feedback || "Recheck evidence";
  }
  res.json(review(id, body.action, body.text, body.feedback, body.follow));
});
app.post("/api/policy", (req, res) => {
  const { key, action } = z
    .object({
      key: z.string().default(""),
      action: z.enum([
        "stop",
        "resume",
        "enable",
        "disable",
        "test",
        "approve",
        "rollback",
      ]),
    })
    .parse(req.body);
  const p = policy(key);
  if (action === "stop" || action === "resume") {
    set("kill", action === "stop" ? "1" : "0");
    if (action === "stop")
      for (const v of policies()) {
        v.enabled = false;
        put(v);
      }
  } else if (action === "test") regression(p);
  else if (action === "approve" || action === "rollback")
    change(p, action === "rollback");
  else if (action === "disable") reset(p, "Admin");
  else if (
    p.streak >= 20 &&
    config("kill") !== "1" &&
    mails().some(
      (m) =>
        m.key === key &&
        m.eligible &&
        m.label.intent === "How-to" &&
        m.label.risk === "low",
    )
  ) {
    p.enabled = true;
    put(p);
  } else {
    res.status(409).json({ detail: "Not eligible" });
    return;
  }
  audit("Administrator · " + action, key);
  res.json(p);
});
app.use(express.static("public"));
app.get("/{*path}", (_, res) => res.sendFile("index.html", { root: "public" }));
const errors: express.ErrorRequestHandler = (err, _req, res, _next) => {
  const invalid = err instanceof z.ZodError || err instanceof SyntaxError;
  console.error(JSON.stringify({ event: "error", type: err.name }));
  res.status(invalid ? 422 : 409).json({
    detail: invalid
      ? "Check required fields and formats."
      : "Action unavailable. Check service status or refresh your view.",
  });
};
app.use(errors);
async function boot() {
  if (!live && env.SEED !== "0" && !config("seeded")) {
    const items = z
      .array(incoming)
      .parse(JSON.parse(readFileSync("../data/emails/inbox.json", "utf8")));
    for (const m of items.slice(0, 8).reverse()) await ingest(m);
    set("seeded", "yes");
  }
  app.listen(Number(env.PORT || 3000), env.BIND || "0.0.0.0", () =>
    console.log('{"event":"ready"}'),
  );
}
void boot();
