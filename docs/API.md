# HTTP integration guide

All endpoints use JSON except the direct multipart upload and file downloads. Run a single local instance per business. Publicly exposing any service bypasses the intended single-operator trust boundary. The dashboard on port 3000 is the gateway. When an admin PIN is configured, send HTTP Basic credentials with username `admin` over a private channel. Internal Python ports are intended only for trusted localhost development. Use `GET /health` on each port.

## Brain on 8101

Visit [OpenAPI](http://localhost:8101/openapi.json) or [interactive documentation](http://localhost:8101/docs). The gateway passes `/api/v1` through unchanged. For example, in a fresh demo use the following calls.

```sh
B=http://localhost:8101/api/v1
curl -fsS "$B/knowledge/stats"
curl -fsS "$B/knowledge/search" -H "Content-Type: application/json" \
  -d '{"question":"edit footer","kind":"article","limit":3}'
curl -fsS "$B/knowledge/query" -H "Content-Type: application/json" \
  -d '{"question":"How do I edit the footer?","session":"walkthrough"}'
```

| Method and path under /api/v1 | Contract |
| --- | --- |
| GET /knowledge/sessions | Recent conversations with their most recent question. |
| GET /knowledge/screens | Progress, references, OCR, vision and failure counts. |
| POST /knowledge/screens?limit=25 | Start a resumable batch of 1 to 500 images. |
| POST /knowledge/upload | Text PDF as base64 data and title. Limit 1.4 MB, 80 pages and 60,000 characters. |
| GET /knowledge/stats | Article, document, question, pending, chunk, analyzed-image and revision counts. Latest sync and mode. |
| POST /knowledge/search | `question` of 2–5,000 characters. Optional `limit` of 1–10, default 5. Optional `kind` of article, custom or expert. Returns a ranked array with URL, title, section, image, excerpt, score and coverage. |
| POST /knowledge/query | Same inputs plus optional session and `escalate`, default true. Returns answer, status, confidence, citations, expert_ticket_id, model, latency_ms, usage, estimated_cost_usd and chat_id. |
| GET /knowledge/chat/{session} | Last 40 exchanges, oldest first. Session identifies history, not authentication. |
| GET /knowledge/documents | Document metadata and current row IDs. |
| GET /knowledge/documents/{id} | Full text, breadcrumb, links and available image status. Re-fetch the list after a sync. |
| POST /knowledge/documents | Supply title and body. Reusing a title replaces its operator document. |
| POST /knowledge/sync | JSON null for the full sitemap or an array of up to 100 allowed HTTPS article URLs. Returns 202. Poll GET /knowledge/sync-history. |
| GET /expert-tickets | Tickets and revision list. |
| POST /expert-tickets | Supply question and optional context. Returns the open ticket ID. |
| POST /expert-tickets/{id}/resolve | Supply expert and answer. Repeat to edit. |
| POST /expert-tickets/{id}/revoke | Empty object. Reopens a ticket. |
| POST /expert-tickets/{id}/rollback/{version} | Empty object. Use the revision ID. |
| POST /feedback | Supply chat_id, rating of 1 or -1 and optional note. |

Treat `unknown` or `unavailable` as a stop on factual claims even when HTTP succeeds. Only `answered` with usable citations can ground a statement. Internal source paths beginning with a slash resolve on the dashboard origin. Empty usage and a null cost mean there is no measured model consumption. Bad payloads normally return 422, busy operations 409, missing resources 404, rate limits 429. Never retry a consequential write without checking its stored status.

## Inbox on 3000

```sh
curl -fsS http://localhost:3000/api/mail -H "Content-Type: application/json" \
  -d '{"name":"Sam","sender":"sam@example.test","subject":"Footer","body":"How do I edit the footer?"}'
```

POST `/api/mail` accepts an incoming item. Optional `date` is ISO 8601 with offset. Supply `thread` to group messages for the same sender. Duplicate sender, subject, body and date return the existing item. POST `/api/import` accepts `{"items":[...]}` or `{"csv":"sender,name,subject,body\n..."}`. Import at most 100 rows per call. GET `/api/workspace` returns the operator view with mail, policies, audit, usage, projects and metrics.

POST `/api/mail/{id}` accepts `action` from send, reject, negative, regenerate, expert and remind. Supply `text` for a simulated send, `feedback` for a correction or instruction and `follow` as YYYY-MM-DD. POST `/api/policy` accepts a policy key and action from test, approve, rollback, enable, disable, stop and resume. Stop and resume are global. Resume does not re-enable any category.

Use action `link` with numeric `project` to associate a client project, or 0 to unlink. Action `teach` sends a correction for expert review. Action `dispatch` requires live authorized Resend configuration, exact `recipient` and approved `text`. It can contact a real customer. Use `send` only for simulation.

## Studio on 8103

Read [Studio OpenAPI](http://localhost:8103/docs). The gateway prefixes JSON Studio calls with `/studio`. POST `/projects` with name and hourly rate. GET `/projects` lists projects and version summaries. POST `/projects/{id}/meetings` with text returns a version ID. Alternatively send multipart field `file` directly to `/projects/{id}/upload` on 8103. Poll GET `/versions/{id}` until processing ends. GET `/projects/{id}/approved` returns the current baseline.

POST `/versions/{id}/decision` with action review, approve or reject, reviewer and a client-visible note. Open questions need a note of at least ten characters. A stale baseline cannot be approved. GET `/versions/{id}/export/{kind}.{format}` accepts scope, tasks, proposal or changes in Markdown (md) or PDF (pdf). Tasks also support csv. Only approved records can be exported. No endpoint sends a proposal to a client.


POST `/versions/{id}/revise` with the current status, editor, note, rate, proposal, requirements and tasks. Supply requirement id, text and acceptance. Supply task id, description, low, likely and high. Preserve the order and IDs. A successful request returns the ID of a new unapproved version. Changed requirements prompt a fresh product check. Totals and the comparison baseline are server-controlled.
