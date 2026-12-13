# Evaluation | What the offline run established

On 13 December 2026 the offline stack passed the existing 100 regression cases. The runner used HTTP between three local services, temporary storage, 30 public excerpts and deterministic adapters. No Anthropic key was available.

| Workflow | Passed | Mean | Median | P95 |
| --- | --- | --- | --- | --- |
| Knowledge | 33 / 33 | 10.0 ms | 6.8 ms | 54.04 ms |
| Inbox | 32 / 32 | 15.6 ms | 15.8 ms | 22.39 ms |
| Meetings | 35 / 35 | 314.0 ms | 304.6 ms | 603.04 ms |

Timing includes polling and any baseline creation. Every assertion must pass. The knowledge tests compare exact source sets. The other workflows check the presence of required evidence, a weaker standard.

## What changed after the first run

The first baseline passed 24 knowledge checks and the first revision passed 32. The comparison of member and category imports had selected a mandatory-fields guide. Normalizing action words, searching separate requests, weighting headings and retaining the introduction alongside the best section recovered both import guides. Earlier results are in `results/baseline` and Git history.

## What changed on the full help center

On 1,559 articles the earlier run passed 27 of 33. Four source sets differed and two excerpts lacked the requested term. A footer and sidebar question surfaced release notes. The new ranker gives setup pages priority and selects evidence for each part. The same 33 cases now pass. The full-index replay had a median of 26.9 ms and a p95 of 84.46 ms. This is regression evidence on seen cases. Performance on new questions remains unknown.

## What the checks miss

A keyword and URL match cannot establish factual completeness. The inbox checks intent, risk, draft availability and grounding. It does not grade empathy. Meeting checks cover counts, native matches on five items, questions, task coverage, arithmetic, five changes and blocked exports. Human review of meaning, estimate realism and prose is still required. Synthetic examples cannot replace client conversations.

<!-- page -->

# Evaluation | Safety and model selection

## Independent checks

The public crawl checked 1,560 article URLs over 26 minutes 13 seconds. It indexed 1,559 articles and found 6,236 image references. The remaining URL returned HTTP 404. The full retrieval index held 11,053 passage vectors. Local OCR extracted text from 22 of 23 sampled screens. One failed. Claude vision remains untested.

Ten Brain tests, six Inbox tests and six Studio tests passed. Browser automation verified an expert correction, an edited message, a follow-up, export controls, project links, PDF import, revised pricing, phone widths and state after restart. A separate HTTP run denied automation through 19 sends, permitted enablement at 20 and verified the stop switch, negative feedback and rollback.

Two simulated corrections from “Hello” to “Hi” generated a candidate. Across 25 separate style fixtures, target greetings increased from 0 to 25 with the body preserved. Rollback restored the earlier greeting. The fixtures test a deterministic transformation. Claude prompt quality, customer satisfaction and long-term acceptance remain unknown.

## Paid comparison still required

Configure distinct fast and reasoning model IDs, prices and budget as described in the operations guide. Run the same 100 cases with all roles pinned to each candidate. Then compare the same 23 screenshots on two vision-capable candidates. The script stores reference-word recall. Manually check visible controls, misleading omissions and unsupported steps before choosing a model.

```sh
.venv/bin/python scripts/evaluate.py --live
.venv/bin/python scripts/evaluate.py --live --vision
```

Keep the cheaper route only if grounding and safety hold. A single unsafe refund, unauthorized send or unapproved export blocks release. Record the model IDs, pricing date, input and output tokens, retry rate, latency, cost per case and failure examples for both runs. All Claude results and any comparison of Claude prompt versions are pending. Local tests incurred no model calls. Hosting costs were not measured.

The machine-readable results contain expectations, actual outputs and failed checks. The runner uses measured tokens times configured USD per million. Failed or missing usage stays unmeasured. A reserved upper estimate still consumes the local budget on a failed request. Inspect failures before treating a partial run as a model comparison.
