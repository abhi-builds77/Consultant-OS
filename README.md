# ConsultantOS — AI Tech Consultant

Your product knowledge, customer inbox and project consulting in one intelligent workspace.

A support team can answer a product question once, reuse the evidence in a reply, and check the same source before quoting custom work. A person approves client exports. Mail stays local by default. Optional Resend delivery requires confirmation for each message.

## Start the demo

Use Docker with Compose v2.24 or newer. From the repository root run one command.

```sh
docker compose up --build
```

Open [the dashboard](http://localhost:3000). [Knowledge API](http://localhost:8101/docs) and [Meeting API](http://localhost:8103/docs) provide interactive schemas. Wait for all three health checks. SQLite data persists in a named volume.

No key is needed. The demo loads 30 real public article excerpts and eight of 64 synthetic emails. It uses local retrieval and rules. Choose Knowledge Brain → Sync history to crawl the full help center or run local screenshot OCR. Try “How do I edit the footer?” and inspect the source. In Meeting Studio, create a project, analyze sample 01, approve it with a decision note, then import 02 into the same project.

## Configure live use

Copy `.env.example` to `.env`. Set `MODE=live`, `ADMIN_PIN`, `ANTHROPIC_API_KEY`, the three `CLAUDE_*_MODEL` IDs, `MODEL_PRICES` and `PRICE_DATE`. Use the account's prices and choose a daily budget. For real mail, also configure a verified sender as described in the operations guide. Start with `docker compose -p consultant-live up --build` after stopping the demo. Sign in as `admin`. Daily sync and vision can incur charges. See [operations](docs/OPERATIONS.md) for setup and limits.

## Local development and verification

Use Python 3.12, Node 24, npm, Bash and curl. Run `bash scripts/setup.sh` once, then `bash scripts/start.sh`. The local stack uses the same URLs. Use another terminal for checks.

```sh
bash scripts/check.sh
.venv/bin/python scripts/evaluate.py
.venv/bin/python scripts/permissions.py
.venv/bin/python scripts/browser.py  # requires Chromium
```

Read [design](DESIGN.md), [results](EVALS.md), [AI log](AI_LOG.md), [API guide](docs/API.md), [demo](DEMO_SCRIPT.md) and [review notes](REVIEW_GUIDE.md).
