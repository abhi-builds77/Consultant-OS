# Operations and evidence

## Start and isolate

Docker Compose v2.24+ supports the optional env file. `docker compose up --build` works without it. Stop with `docker compose down` to retain data. Use a different project name for each company and mode. Never reuse demo operator knowledge or synthetic examples in live service. The dashboard is available on localhost port 3000. Python APIs bind on localhost ports 8101 and 8103. Set UI_PORT, BRAIN_PORT and STUDIO_PORT for different host mappings.

For local development on Linux or macOS, install Python 3.12, Node 24, npm, curl and Bash. Run `bash scripts/setup.sh` once. Then run `bash scripts/start.sh`. Use a trusted .env file with shell-compatible quoted values. All processes inherit it. In the default local stack, state lives under `runtime`. Override STATE_DIR with an absolute directory. The initial full crawl in the development workspace is under `runtime/crawl`. It is excluded from Git and the source archive. Reproduce the crawl via Knowledge Brain → Sync history → Sync now. Manual sync in demo mode contacts the public site without calling Claude.

## Live configuration

1. Copy `.env.example` to `.env`. Enter your own key privately. Never paste it in a transcript or commit it. Set a long random ADMIN_PIN for the single admin account.
2. Select two different tool-capable Claude IDs available to your account. Set CLAUDE_FAST_MODEL, CLAUDE_REASONING_MODEL and a compatible CLAUDE_VISION_MODEL. Confirm the account’s currently supported IDs with [Anthropic's model list](https://platform.claude.com/docs/en/api/models/list). For the paired vision run both compared models must support screenshots.
3. Look up [Anthropic's prices](https://platform.claude.com/docs/en/about-claude/pricing) on the day you run. Record PRICE_DATE in YYYY-MM-DD and PRICE_SOURCE. MODEL_PRICES is a single-quoted JSON object keyed by every model ID. Each value is a two-number array containing the standard input and output USD prices per million tokens, in that order. Use positive numeric values. No unverified price table ships.
4. Set MAX_DAILY_COST_USD and an account-level limit. The local ledger reserves a conservative per-attempt estimate before a call. A failed attempt without usage keeps its reservation. This may block later requests. Budgets reset by UTC date. Separate volumes and separate hosts have separate counters. The estimate excludes taxes, nonstandard context pricing, provider discounts and infrastructure. Check provider billing before raising a cap.
5. Set MODE=live. Use DAILY_SYNC=0 during paired evaluation or a controlled pilot. With DAILY_SYNC=1 the live scheduler starts a full read if none ran today. Processing thousands of screenshots can take many hours and exceed a small budget. Start with a targeted URL list and confirm usage first. Increase the budget only after reviewing costs. The thin-client timeout may expire during a long job. Check stored records before retrying.
6. Stop the demo then run `docker compose -p consultant-live up --build`. Start the local scripts separately only when ports are free. If the network requires a private build CA, mount a trust bundle as the optional BuildKit secret `proxy_ca` for each service. Keep verification enabled. Runtime access may require a separate trusted CA configured by your administrator.

## Settings

BUSINESS, VOICE and HOURLY_RATE affect copy and new projects. Changing a project rate requires an approved revision. SITEMAP_URL, ALLOWED_HOSTS (comma-separated exact hosts), ARTICLE_PATH and the HTML layout determine crawl coverage. Leave ARTICLE_PATH empty to consider all sitemap URLs. CRAWL_DELAY is seconds. CONCURRENCY is clamped between 1 and 8. Use CHUNK_SIZE and OVERLAP for characters. EMBEDDING_MODEL accepts local-lsa or local-lsa followed by a colon and an integer topic count from 4 to 256. Start with a fresh index when changing dimensions or chunking. Bump POLICY_VERSION to invalidate automation after policy changes. TRANSPORT=local stores simulated sends. TRANSPORT=spool additionally creates JSON files in the state directory. Neither sends mail.

## Screenshots and mail

The live scheduler checks daily and processes up to VISION_BATCH images per pass from the oldest or unprocessed entries. Set VISION_BATCH=0 for manual batches. Knowledge Brain → Sync history shows progress and retry counts. The Docker demo includes Tesseract for local English OCR. Native installations need the tesseract executable. OCR can misread labels.

For outbound delivery use a separate live profile. Set TRANSPORT=resend, RESEND_API_KEY, MAIL_FROM to a verified email address and AUTHORIZE_DELIVERY=yes. Restart the stack. Each reply requires the recipient address to be retyped and confirmed. The provider receipt means acceptance for processing. Check provider logs for delivery. A timeout reserves the original payload. Retry only that identical message within 23 hours. After that the application blocks retries to avoid duplicate sends. Never delete the delivery ledger to force a retry. Automatic delivery is restricted to simulations. Receive mail through the authenticated JSON endpoint or import JSON or CSV.

## Validation

Run all commands from the root after local setup. The evaluation, permissions and browser runners use disposable workers on 18101, 18103 and 18300. Run them sequentially.

```sh
bash scripts/check.sh
.venv/bin/python scripts/evaluate.py
.venv/bin/python scripts/permissions.py
npm --prefix task2-inbox-agent run eval:style
.venv/bin/python scripts/browser.py
.venv/bin/python scripts/workflows.py
PYTHONPATH=.:task1-knowledge-brain .venv/bin/python scripts/verify_images.py
```

With a running local stack, `.venv/bin/python scripts/mcp_check.py` negotiates both MCP sessions and performs one public article query. After the full help center sync, `.venv/bin/python scripts/full_index.py` reruns the 33 knowledge cases on the local demo at port 8101 without creating tickets or histories. The script refuses live mode. The results for 1,559 articles are in `results/full-index.json`. The default dashboard reports the separate isolated 30-excerpt benchmark.

Browser tests use Chromium from PATH or Playwright's installed browser. Install locally with `.venv/bin/python -m playwright install chromium` if needed. The public image check requires Internet access. Refresh the 30 samples with `PYTHONPATH=.:task1-knowledge-brain .venv/bin/python scripts/sample.py` only when intentionally changing the benchmark. To generate a crawl report set STATE_DIR to the completed crawl directory, keep the same PYTHONPATH and run `.venv/bin/python scripts/crawl_report.py`.

```sh
.venv/bin/python scripts/evaluate.py --live
.venv/bin/python scripts/evaluate.py --live --vision
```

The live evaluation runner takes credentials from the local .env file. It launches workers pinned to one model at a time, disables the scheduler, and uses the same captured public documents. The evaluation ledger is local, separate from Docker. The default daily cap may leave cases unavailable. Recheck call status, token availability and provider billing. Do not treat interrupted or budget-blocked cases as a completed comparison. Inspect the per-task JSON and the model summaries under results. Manually grade factual completeness, unsupported commitments, tone, missed requirements and visual labels. Save exact prompts, model versions, pricing date and original evidence with the report. A vision cache hit reuses a prior interpretation. For fresh live timings use isolated storage and account-level limits.

## Integration options and limits

A local MCP client can launch `.venv/bin/python scripts/brain_mcp.py` for public article search. The private `scripts/studio_mcp.py` exposes project_info and approved_scope. Both use stdio and HTTP only. Set BRAIN_URL and STUDIO_URL when needed. Grant the private tools only to trusted operators. They cannot send mail, change a scope or access a shell.

Use one trusted operator per installation. There is no tenant or role isolation. ADMIN_PIN protects the gateway and both Python APIs. The health checks stay public. Set the same PIN in the MCP client environment. Use private loopback or a trusted network and TLS. SQLite, transcripts, prompts, drafts and audit rows are plaintext. Do not upload confidential or personal records without appropriate authorization and a retention policy. Live model calls transmit supplied content to Anthropic. Filter and de-identify customer inputs before a trial. Dependency logs, regex instruction filters, DNS checks and revision controls are defensive layers, not a guarantee. Restrict network egress independently. Do not connect the simulation to a real sending account.

A failed workflow can be retried with the same transcript. Rejected versions stay closed. Use Edit version for wording, rates, tasks and ranges. Add a meeting to include or remove requirements. A new version needs fresh approval before export. Review exported client-visible notes. PDF uses Vera, which has limited script coverage. Use Markdown if a glyph is missing. Workflows support up to 64 input windows, 45 active items, 180 structured steps and 20 minutes. The meeting UI rejects large files. The direct upload endpoint accepts UTF-8 TXT or MD up to 1.5 MB and 500,000 characters. For larger meetings, divide by agenda, review one phase, then add another.

## Actual meeting evidence

Arrange three recorded role-play calls with a friend who consents. Record discovery and a follow-up that changes the first scope, then a second client's discovery. Preserve originals privately. Transcribe speaker names and timestamps, redact private details, and inspect the text against the recording. Create a new project and import each file from Meeting Studio. Approve the first version only after reviewing it. Use its IDs when clarifying the follow-up. Create a separate project for the third call. Keep synthetic examples labelled. Follow the evaluator’s approved private sharing method for recordings, transcripts and complete Codex conversations.

## Reproducing this cloud build

This workspace tested Compose with temporary port overrides to leave the native preview running. On a cloud machine that intercepts TLS, the included optional overlay mounts the machine's combined CA bundle during package installation. It does not embed that file in the image.

```sh
UI_PORT=19300 BRAIN_PORT=19101 STUDIO_PORT=19103 \
  docker compose -f docker-compose.yml -f compose.cloud.yml up --build -d --wait
```

Use ordinary Compose on a machine with direct package registry access. Regenerate the seven-page review copy after editing the required Markdown files with `.venv/bin/python scripts/packet.py`. The renderer expects the shipped section breaks and checks for overflow.
