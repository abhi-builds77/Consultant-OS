import { DatabaseSync } from "node:sqlite";
import { readFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { createHash } from "node:crypto";
import type { Mail, Policy, Event } from "./types.js";
export const env = process.env,
  live = env.MODE === "live",
  business = env.BUSINESS || "Brilliant Directories";
export const dir = resolve(env.STATE_DIR || "../runtime");
mkdirSync(dir, { recursive: true });
export const db = new DatabaseSync(dir + "/inbox.sqlite");
export const usage = new DatabaseSync(dir + "/usage.sqlite");
usage.exec(
  `PRAGMA busy_timeout=15000;PRAGMA journal_mode=WAL;create table if not exists calls(id integer primary key,at text,task text,reason text,model text,version text,attempt int,input int,output int,cost real,ms int,status text)`,
);
db.exec(
  `PRAGMA journal_mode=WAL;create table if not exists box(id text primary key,data text);create table if not exists policies(id text primary key,data text);create table if not exists audit(id integer primary key,data text);create table if not exists config(key text primary key,value text);create table if not exists drafts(id integer primary key,mail text,data text);`,
);
export const now = () => new Date().toISOString();
export const hash = (s: string) => createHash("sha256").update(s).digest("hex");
function items<T>(table: "box" | "audit" | "policies", limit = 5000): T[] {
  return db
    .prepare("select data from " + table + " order by rowid desc limit ?")
    .all(limit)
    .map((r) => JSON.parse(String(r.data)) as T);
}
export const mails = () => items<Mail>("box");
export const events = () => items<Event>("audit", 250);
export const policies = () => items<Policy>("policies");
export function audit(event: string, id = "", detail = "") {
  db.prepare("insert into audit(data) values(?)").run(
    JSON.stringify({ time: now(), event, id, detail }),
  );
}
export function get(id: string) {
  const r = db.prepare("select data from box where id=?").get(id);
  return r ? (JSON.parse(String(r.data)) as Mail) : undefined;
}
export function save(m: Mail) {
  db.prepare(
    "insert into box values(?,?) on conflict(id) do update set data=excluded.data",
  ).run(m.id, JSON.stringify(m));
}
export function policy(key: string): Policy {
  return (
    (JSON.parse(
      String(
        db.prepare("select data from policies where id=?").get(key)?.data ??
          "null",
      ),
    ) as Policy | null) ?? {
      key,
      streak: 0,
      enabled: false,
      version: 1,
      guidance: "",
      history: [],
      candidate: "",
    }
  );
}
export function put(p: Policy) {
  db.prepare("insert or replace into policies values(?,?)").run(
    p.key,
    JSON.stringify(p),
  );
}
export function config(k: string) {
  return db.prepare("select value from config where key=?").get(k)?.value;
}
export function set(k: string, v: string) {
  db.prepare("insert or replace into config values(?,?)").run(k, v);
}
export function reset(p: Policy, reason: string) {
  p.enabled = false;
  p.streak = 0;
  put(p);
  audit("Automation reset", p.key, reason);
}
const promptFingerprint = hash(
  ["classify", "draft"]
    .map((name) => readFileSync("prompts/" + name + ".md", "utf8"))
    .join("|"),
);
export function reconcile(rev: number) {
  const id = hash(
    [
      rev,
      env.VOICE,
      env.TRANSPORT,
      business,
      env.CLAUDE_FAST_MODEL,
      env.CLAUDE_REASONING_MODEL,
      live,
      env.POLICY_VERSION || "1",
      promptFingerprint,
    ].join("|"),
  );
  if (config("policy") !== id) {
    for (const p of policies()) reset(p, "Knowledge, model or policy changed");
    set("policy", id);
  }
}
export function atomic<T>(fn: () => T): T {
  db.exec("begin immediate");
  try {
    const v = fn();
    db.exec("commit");
    return v;
  } catch (e) {
    db.exec("rollback");
    throw e;
  }
}
