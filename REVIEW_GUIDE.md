# Technical review | 30 minutes

Spend five minutes tracing the diagram, ten minutes on the three workflows, five on failures and measurements, and ten on the requested code change. Work through the source until you can explain it line by line. Do not submit code you cannot explain.

## Repository walkthrough

| Entry point | What to follow |
| --- | --- |
| docker-compose.yml, scripts/start.sh | Health checks, startup order, URLs and state directories. |
| common/core.py, common/model.py | Settings, database creation, request limits, model tool calls and usage reservations. |
| task1-knowledge-brain/app/web.py | Allowed hosts, DNS check, robots, retries, sitemap and article extraction. |
| app/sync.py, store.py, vision.py, upload.py | Source checkpoints, chunk creation, removal, screenshot descriptions and isolated PDF parsing. |
| app/search.py, main.py | Vector snapshot, ranking, grounding, ticket revisions and FastAPI schemas. |
| task2-inbox-agent/src/types.ts, brain.ts | Strict incoming, label and evidence contracts. HTTP integration. |
| src/agent.ts, claude.ts | Risk floors, draft construction, consent, delivery, model validation and metering. |
| src/learning.ts, store.ts | Style examples, regression, version rollback, SQLite transactions and audit. |
| src/transport.ts | Recipient confirmation, dispatch reservations and duplicate protection for Resend. |
| src/server.ts, ui.ts, ui.css | Same-origin API gateway, dashboard, browser controls and responsive layouts. |
| task3-meeting-scope/agents/contracts.py, workflow.py | Pydantic handoffs, transcript windows, changes, capability queries and bounded review. |
| app/main.py, app/export.py | Background jobs, approval transaction and shared output formatting. |
| scripts/evaluate.py, browser.py, permissions.py, workflows.py | Disposable HTTP processes, case checks, project links, revised quotes and approvals. |
| scripts/brain_mcp.py, studio_mcp.py | Narrow read-only MCP tools over HTTP. |

## Questions to rehearse

1. **Where does the main saving come from?** One verified answer can serve a chat, an inbox reply and a capability decision. A configuration task can replace a speculative custom estimate.
2. **Why these languages?** Python supports asynchronous content processing and typed model contracts. TypeScript gives the inbox and its browser controls a shared checked data model. The assignment sets the boundaries.
3. **Why HTTP?** The Brain is responsible for all evidence. Independent clients cannot drift into separate knowledge implementations. An outage is explicit and testable.
4. **Why SQLite?** It persists locally with transactions and no database server. Each workflow uses its own file. Sharing one volume is a deployment convenience with no tenant isolation.
5. **How does a crawl begin?** The scheduler or an operator invokes sync. Web.discover recurses through nested sitemaps, limits depth by visited count and extracts last-modified values. ARTICLE_PATH selects articles.
6. **What keeps the crawler polite?** Workers share per-host locks and request start times. Robots rules, delay, retries, network timeouts and size ceilings apply.
7. **What if a sync stops?** SQLite checkpoints persist completed URLs. The next run compares the previous interrupted start time and stamps. A manual run can resume the same day.
8. **What if the sitemap is empty?** Discovery fails before pruning. A large drop in coverage also blocks bulk removal. Missing individual pages require investigation if a site changes routing.
9. **How are images linked?** The parent metadata holds references. Valid bytes and the selected model form a cache key. Successful descriptions get separate chunks with the parent and image URL.
10. **What is RAG here?** Retrieve ranked passages, supply them as numbered evidence and require structured citations. The server maps valid indices to canonical sources. The demo quotes indexed text.
11. **How does vector search work?** Fit TF-IDF over normalized terms and reduce it with truncated SVD. Save the vocabulary, IDF, components and normalized vectors. A query is projected into that same space. Dot products compare direction.
12. **Why combine keywords?** Exact control names and short UI labels matter. The ranker combines strong vector matches with a lookup of passages containing the query terms. Setup guides get priority for configuration questions.
13. **Is confidence a probability?** No. It is a bounded retrieval score reduced to the weakest cited match. A validated index alone cannot prove a factual claim.
14. **What prevents a false expert correction?** The operator must explicitly approve it. Feedback is separate. Previous answers remain in revisions, with rollback and revocation. Real teams still need authenticated reviewer identities.
15. **How does a message enter?** Parse and validate JSON or CSV, hash the identity fields for deduplication, obtain the matching sender's thread, classify, query evidence and draft.
16. **What if the Brain is down?** The agent holds the message and leaves the operator a manual path. The consultant records uncertainty and investigation work.
17. **What does same kind mean?** The exact business, intent, risk and first source title form the key. A source revision invalidates existing permissions. A source title can still be broad, so split broad categories before real-world use.
18. **What is an unchanged reply?** Normalize CRLF, trailing spaces and final newline characters. Preserve internal spacing, punctuation, case and numbers.
19. **Why 20 approvals?** It is the specified minimum. Only eligible unchanged human sends count. The administrator must still enable the category and each new draft must pass the gate. Automation is limited to simulated mail. Every external send requires a person to confirm the recipient.
20. **How can automation stop?** Reject, edit, flag negative feedback, change policy, activate guidance or press the stop switch. The audit records those decisions. Automated sends never extend the human streak.
21. **What does learning change?** It retrieves approved style summaries and counts repeated corrections. A style candidate must improve held-out results before human activation. No training updates model weights.
22. **How is privacy limited?** Only allowlisted style phrases and lengths cross conversations. The same sender and thread supply context. Plaintext storage and live provider access remain explicit risks.
23. **How do tool calls work?** Anthropic receives a named tool and JSON schema. The tool payload is validated before use. A meeting lookup produces a question. The host restricts execution to the configured Brain API.
24. **What does MCP add?** An authorized local client can search public articles or read a project baseline using standard tool schemas. It cannot invoke arbitrary SQL, a terminal or a mail transport.
25. **What happens to long meetings?** The parser creates numbered windows. Each produces structured notes. A reduction retains needs and deduplicates summary fields. Exact quote checks point to original lines. Oversize inputs stop explicitly.
26. **How are guesses handled?** Ideas and unanswered questions go to review. Offline cue detection is imperfect. Unverified product fit yields investigation hours and an open question.
27. **How are changes applied?** Begin with the approved baseline. Prefer explicit requirement IDs. Otherwise compare content terms. Weak or tied references require clarification. Unchanged tasks keep their estimates.
28. **Who validates arithmetic?** Task validators enforce ordered ranges. Python sums each column and multiplies likely hours by the rate. Additional quotation is the positive part of the net change.
29. **Why a bounded reviewer?** A second estimator pass can repair missing coverage or poor task splits. The loop stops after two attempts. Broken coverage prevents a completed version.
30. **Can someone bypass the export button?** The HTTP handler itself requires approved status. The browser suite requests a draft export and asserts HTTP 403.
31. **What does a follow-up invalidate?** It creates a separate version. The approved record remains current until a replacement is approved. A competing stale draft cannot be promoted.
32. **What makes model routing provisional?** No paid comparison has run. The live script pins every role to each candidate to compare complete workflows. Isolating a single role requires fixing other model choices in a separate experiment.
33. **How are costs bounded?** A transaction reserves estimated input and maximum output cost before each attempt. Measured usage replaces the reserve. Unknown usage retains a conservative hold. Provider limits are the final control.
34. **How do you test without an API key?** Run deterministic adapters, a local test HTTP server, mocked invalid outputs, then the real local stack. Distinguish these from a paid prompt evaluation.
35. **What failed in evaluation?** An earlier combined CSV query selected the mandatory-fields article. Splitting the question recovered both import guides. The revised search passed all 33 checks on the full index. Those checks cover known source sets and keywords, and cannot establish how well answers handle new requests.
36. **Where would this break at scale?** SVD rebuilds, synchronous SQLite work, sequential capability calls, a shared admin identity and a large dashboard response limit concurrency. Use incremental embeddings, per-user access control and queues before scaling.

## Five changes to practice

1. Add a customer intent to `types.ts` and a risk rule to `agent.ts`. Test an unseen phrase and a mixed refund.
2. Add a validated category filter to the Brain search contract. Test it alongside source kind filtering.
3. Change routine reminder timing in `agent.ts`. Verify urgent follow-ups still use one day.
4. Add task complexity to the visible Studio estimate row and a regression assertion for its CSV column.
5. Add a median token measure to `scripts/evaluate.py`. Return null when no usage exists. Exercise both empty and populated ledgers.

Each time, state the invariant first, write a small failing assertion, make the smallest change and run the relevant checks. Leave real credentials out of the screen recording.
