# Design | Where the work gets stuck

A small agency can lose the margin on a small job before anyone writes code. A support lead looks for a setting. An engineer repeats the search before quoting. A client adds a request in the second meeting and nobody revises the estimate. ConsultantOS links these three decisions through evidence and approval.

## One place to verify a claim

The Knowledge Brain owns the help center. The inbox and the consultant both ask it over HTTP. That lets one correction reach both workflows. When an article disappears, the team can remove the evidence once. Existing correspondence and approved scopes remain historical records.

```mermaid
flowchart TD
  U[Reviewer] --> I[Inbox Agent and dashboard / TypeScript]
  I -->|HTTP| B[Knowledge Brain / Python]
  I -->|HTTP| S[Meeting Studio / Python]
  S -->|HTTP| B
  H[Allowed help center] --> B
  B --> K[(Articles, vectors and tickets)]
  I --> M[(Mail, approvals and learning)]
  S --> P[(Projects, versions and decisions)]
  B --> C[Claude and shared usage ledger]
  I --> C
  S --> C
```

The dashboard is a small TypeScript bundle served by Express. It proxies the Python APIs so a browser has one origin. Each service owns its SQLite database. They share a metering database so simultaneous requests compete against the same daily budget. A single Docker volume simplifies a local review. It provides no storage isolation.

## Four-day priorities

The first screen surfaces work waiting for a decision. Operators can inspect a citation, edit a draft, review an estimate and see why delivery is blocked. The local mail transport protects recipients during a demo. Enterprise login, CRM synchronization, billing and distributed workers are deferred. These need customer access, permission design and operational ownership beyond the prototype.

The default company is Brilliant Directories. Changing the business requires a new storage profile, domain allowlist, article path, voice and rate. The extractor expects structured HTML and would need adjustment for a JavaScript-only help center.

<!-- page -->

# How a correction becomes reusable

A confident but outdated answer can turn into a refund dispute or a bad quote. Every answer needs a path back to a document, and the team needs a way to withdraw it.

## Ingestion and updates

The crawler reads nested sitemaps, keeps category and folder information, checks robots rules and spaces requests per host. Three workers share a one-second start interval by default. Each success records URL, timestamps, validators and progress. An interrupted run can skip already completed entries when resumed. The live scheduler checks every 15 minutes for a new UTC day. Operators can start a manual run.

A changed timestamp triggers a fresh request. Otherwise validators allow an HTTP 304. Content hashes avoid rewriting unchanged documents. A 404 or 410 retires a tracked source. A complete sitemap can retire missing tracked URLs. Empty, malformed or unusually small maps block bulk pruning. An interrupted or failed sync is visible in history.

A screenshot gets a separate record in its parent article. The live path checks host, bytes, image dimensions, media type and file validity before Claude sees it. A content and model hash reuses a description. Each description becomes a searchable passage with an image URL. A separate worker records retries, retains the last good description and supports local OCR. The 23 downloaded test images still need a paid vision evaluation.

## Retrieval and expert review

A heading starts a new section. Long sections use overlapping windows. The index combines term overlap, title similarity and cosine similarity in a local latent semantic analysis space. A vocabulary, inverse document frequencies, topic basis and normalized vectors persist in SQLite. Term postings narrow the candidates. The ranker favors specific setup pages over release notes. Small changes project onto the existing basis. Larger changes trigger a refit.

The answer tool receives numbered passages. The server rejects missing or invalid source indices. A score reflects matching evidence. It is not a calibrated probability. A real source can still be misread. An unknown answer creates a ticket. An expert signs the correction, which enters the same index. Revoke removes it, and restore writes a new revision from an earlier answer. A thumbs-down alone cannot teach policy.

<!-- page -->

# What humans control

## Inbox decisions

The agent classifies intent, urgency, risk, sentiment and actions. Rules can increase risk even when Claude misses a cue. A product inquiry goes to the Brain. Missing evidence, an outage or suspicious instructions hold the message. The editor shows internal citations. Real sends require live mode, Resend opt-in and a typed recipient. A durable reservation protects retries after a timeout.

A category combines business, intent, risk and source title. Only a well-supported low-risk how-to can qualify. Twenty consecutive unchanged, eligible human sends make that category eligible for administrator enablement. The comparison preserves case, punctuation and internal spaces. An edit, rejection, escalation or negative feedback resets it. Automatic replies add nothing. Policy or evidence changes invalidate permissions. Emergency stop disables all active categories.

The audit trail retains drafts, replies, edits and source references. Similar approved replies contribute only allowlisted style markers and length. Repeated edits can suggest tone, numbered steps, shorter paragraphs or a clarifying question. A 25-item check must improve the target style and preserve the body. An operator approves each change and can roll it back. This is a narrow, reversible writing aid. No model weights change.

## Consulting decisions

The analyst extracts evidence from transcript windows. A reducer merges the structured results. Each accepted quote must occur on an original line. The consultant asks the Brain about new and revised requirements. Unverified fit becomes investigation. The estimator proposes tasks and three hour ranges. The senior reviewer can trigger one revision. The composer writes the narrative. Python totals the tasks at the project's rate.

The latest approved version supplies the baseline. Stable IDs carry unchanged work forward. Ambiguous references become questions. A change request reports additions, modifications, removals and the net quote. The server blocks exports until a reviewer approves. Open issues need a written decision. Editing a scope creates a new draft. Approval switches exports to that version. Rates and quarter-hour ranges are recalculated in code.

## Cost and risk

Fast Claude routes handle simple requests. Reasoning handles complex mail, changes and review. Vision reads images. Selection remains provisional until paired trials. The SDK boundary validates tool results, meters requests and limits retries. Untrusted text cannot call a delivery tool. Before real customer use, add per-user permissions, retention controls, encrypted storage, per-client access tests and a staging mail provider.
