import { z } from "zod";
import { evidence } from "./types.js";
import { env } from "./store.js";
export const brain = env.BRAIN_URL || "http://127.0.0.1:8101";
export async function read(path: string, data?: unknown): Promise<unknown> {
  const result = await fetch(brain + "/api/v1/" + path, {
    method: data ? "POST" : "GET",
    headers: { "content-type": "application/json" },
    body: data ? JSON.stringify(data) : undefined,
    signal: AbortSignal.timeout(115000),
  });
  if (!result.ok) throw Error("Brain unavailable");
  return result.json();
}
export async function lookup(question: string) {
  const { revision } = z
    .object({ revision: z.number() })
    .parse(await read("knowledge/stats"));
  const facts = evidence.parse(
    await read("knowledge/query", { question, escalate: true }),
  );
  return { ...facts, revision };
}
export async function expert(question: string, context: string) {
  return z
    .object({ id: z.number() })
    .parse(await read("expert-tickets", { question, context })).id;
}
