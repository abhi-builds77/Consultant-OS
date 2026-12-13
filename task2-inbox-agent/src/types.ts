import { z } from "zod";
export const incoming = z.object({
  sender: z.email().max(254),
  name: z.string().max(90).default(""),
  subject: z
    .string()
    .regex(/^[^\r\n]+$/)
    .trim()
    .min(1)
    .max(240),
  body: z.string().trim().min(1).max(4500),
  thread: z.string().max(150).optional(),
  date: z.iso.datetime({ offset: true }).optional(),
});
export type Incoming = z.output<typeof incoming>;
export const categories = [
  "How-to",
  "Technical support",
  "Bug",
  "Feature request",
  "New project",
  "Quotation",
  "Refund",
  "Cancellation",
  "Billing",
  "Complaint",
  "Follow-up",
  "Account access",
  "Sales",
  "Urgent",
  "Suspicious",
  "Other",
] as const;
export const classification = z.object({
  intent: z.enum(categories),
  risk: z.enum(["low", "medium", "high"]),
  urgency: z.enum(["routine", "urgent"]),
  sentiment: z.enum(["positive", "neutral", "negative"]),
  actions: z.array(z.string().max(300)).max(8),
  intents: z.array(z.enum(categories)).max(8),
  objective: z.string().max(500),
  missing: z.array(z.string().max(240)).max(6),
  questions: z.array(z.string().max(350)).max(3),
});
export type Label = z.infer<typeof classification>;
export const cite = z.object({
  title: z.string(),
  url: z.string(),
  excerpt: z.string(),
  image: z.string().optional(),
});
export type Citation = z.infer<typeof cite>;
export const evidence = z.object({
  answer: z.string(),
  status: z.enum(["answered", "unknown", "unavailable"]),
  citations: z.array(cite),
  confidence: z.number().min(0).max(1),
  expert_ticket_id: z.number().nullable(),
});
export type Evidence = z.infer<typeof evidence>;
export interface Mail extends Incoming {
  id: string;
  thread: string;
  date: string;
  label: Label;
  status: "review" | "rejected" | "sent" | "automatic" | "unavailable";
  key: string;
  draft: string;
  original: string;
  final: string;
  feedback: string;
  follow: string;
  diff: string;
  model: string;
  version: number;
  eligible: boolean;
  citations: Citation[];
  confidence: number;
  ticket: number | null;
  reason: string;
  time: string;
  usage: number[];
  examples: string[];
  revision: number;
  project?: number;
  correction?: string[];
  receipt?: string;
  pendingText?: string;
  evidenceNote?: string;
  draftPolicy?: string;
  learningTicket?: number;
}
export interface Policy {
  key: string;
  streak: number;
  enabled: boolean;
  version: number;
  guidance: string;
  candidate: string;
  history: { guidance: string; version: number }[];
  result?: {
    passed: boolean;
    total: number;
    baseline: number;
    improved: number;
  };
}
export interface Event {
  time: string;
  event: string;
  id: string;
  detail: string;
}
