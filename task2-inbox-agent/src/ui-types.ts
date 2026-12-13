import type { Mail, Policy, Event, Citation } from "./types.js";
export type Sync = {
  started: string;
  status: string;
  counts: Record<string, number>;
};
export type Stats = {
  documents: number;
  articles: number;
  chunks: number;
  pending: number;
  latest: Sync[];
  syncing: boolean;
  questions: number;
  descriptions: number;
  daily: boolean;
};
export type Project = {
  name: string;
  id: number;
  rate: number;
  versions: { id: number; created: string; status: string; stage: string }[];
};
export type Workspace = {
  business: string;
  delivery: boolean;
  transportRequested: boolean;
  configured: boolean;
  live: boolean;
  voice: string;
  models: string[];
  budget: number;
  rate: number;
  mails: Mail[];
  events: Event[];
  policies: Policy[];
  kill: boolean;
  stats: Stats | null;
  projects: Project[] | null;
  results: Record<
    string,
    { count: number; passed: number; median_ms: number; p95_ms: number }
  >;
  calls: {
    at: string;
    task: string;
    reason: string;
    model: string;
    status: string;
    input: number;
    output: number;
    cost: number;
    ms: number;
  }[];
  metrics: { calls: number; tokens: number; cost: number | null };
};
export type Ticket = {
  id: number;
  question: string;
  context: string;
  status: string;
  created: string;
  revisions: { id: number; answer: string; expert: string }[];
};
export type Article = {
  id: number;
  title: string;
  body: string;
  url: string;
  kind: string;
  images: number;
  meta: {
    images?: {
      url: string;
      description?: string;
      status: string;
      alt?: string;
    }[];
    breadcrumb?: string[];
  };
};
export type Chat = {
  id: number;
  question: string;
  response: {
    status: string;
    answer: string;
    confidence: number;
    citations: Citation[];
    expert_ticket_id: number;
  };
};
type Requirement = {
  id: string;
  text: string;
  quote: string;
  meeting: number;
  line: number;
  acceptance: string;
  kind?: string;
  edited?: boolean;
};
type Trace = {
  name: string;
  model: string;
  valid: boolean;
  latency_ms: number;
};
export type Version = {
  id: number;
  status: string;
  stage: string;
  source: string;
  preview: string;
  prior?: Requirement[];
  trace: Trace[];
  project: number;
  scope?: {
    proposal: {
      summary: string;
      milestones: string[];
      exclusions: string[];
      assumptions: string[];
      risks: string[];
    };
    discovery: Record<string, string[]>;
    rate: number;
    requirements: Requirement[];
    capabilities: {
      id: string;
      approach: string;
      reason: string;
      sources: Citation[];
    }[];
    review: { issues: string[]; questions: string[] };
    tasks: {
      id: string;
      description: string;
      low: number;
      likely: number;
      high: number;
      complexity: string;
      dependencies: string[];
      risks: string[];
      assumptions: string[];
    }[];
    trace: Trace[];
    changes: Record<string, string[]>;
    cost: number;
    delta_cost: number;
    additional: number;
    delta_hours: number;
    totals: Record<string, number>;
  };
};
