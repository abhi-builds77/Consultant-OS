# Evaluation | What the offline run established

On 12 December 2026 the offline stack passed 99 of 100 cases. The runner used real HTTP between local services, empty temporary databases, 30 captured excerpts and deterministic adapters. The numbers below measure those adapters. No Anthropic key was available.

| Workflow | Passed | Mean | Median | P95 |
| --- | --- | --- | --- | --- |
| Knowledge | 32 / 33 | 17.2 ms | 11.6 ms | 24.09 ms |
| Inbox | 32 / 32 | 20.3 ms | 19.8 ms | 33.95 ms |
| Meetings | 35 / 35 | 330.7 ms | 328.4 ms | 622.8 ms |

Timing covers the local case, including polling and any baseline creation. A cold knowledge case includes index work. Every assertion must pass. Mean assertion scores were 98.99%, 100% and 100%. The runner's schema checks passed on all cases. Exact source sets matched 32 of 33 knowledge cases. The other services check presence of required evidence, a weaker standard.

## What changed after the first run

The baseline passed 24 knowledge cases. A title match could return an isolated fragment or a short sentence about the wrong control. The revised retriever weights body overlap, retains nearby sections on short pages and can look up two parts separately. It passed 32 cases on the same inputs. The other two workflows stayed at 32 and 35 passes. The original files are in `results/baseline`. The rerun measures regression on seen cases. It cannot estimate accuracy on fresh customer questions.

One comparison of CSV imports cited the mandatory-fields guide alongside the categories article. The expected source was the members import guide. A reviewer should inspect both links before replying. Future work should evaluate a reranker on unseen multi-article questions.

## What changed on the full help center

With 1,559 articles, the same 33 knowledge questions passed 27 times. Median latency was 319.4 ms and p95 was 858.23 ms. Four source sets differed and two excerpts missed a target term. The combined footer and sidebar query picked a software update. This larger test better reflects the ambiguity an operator will see.

## What the checks miss

A keyword and URL match cannot establish factual completeness. The inbox checks intent, risk, draft availability and grounding. It does not grade empathy. Meeting checks cover counts, native matches on five items, questions, task coverage, arithmetic, five changes and blocked exports. Human review of meaning, estimate realism and prose is still required. Synthetic examples cannot replace client conversations.

<!-- page -->

# Evaluation | Safety and model selection

## Independent checks

The public crawl checked 1,560 article URLs over 26 minutes 13 seconds. It indexed 1,559 articles and found 6,236 image references. The remaining URL returned HTTP 404. The full retrieval index held 11,053 passage vectors. All 23 sampled images downloaded and decoded. No screenshot interpretation has been scored.

Eight Brain tests, three inbox tests and five Studio tests passed. Browser automation verified an expert correction, an edited message, a follow-up, export controls, desktop and phone widths, and state after restart. A separate HTTP run denied automation through 19 sends, permitted enablement at 20 and verified the stop switch, negative feedback and rollback.

Two simulated corrections from “Hello” to “Hi” generated a candidate. Across 25 separate style fixtures, target greetings increased from 0 to 25 with the body preserved. Rollback restored the earlier greeting. The fixtures test a deterministic transformation. Claude prompt quality, customer satisfaction and long-term acceptance remain unknown.

## Paid comparison still required

Configure distinct fast and reasoning model IDs, prices and budget as described in the operations guide. Run the same 100 cases with all roles pinned to each candidate. Then compare the same 23 screenshots on two vision-capable candidates. The script stores reference-word recall. Manually check visible controls, misleading omissions and unsupported steps before choosing a model.

```sh
.venv/bin/python scripts/evaluate.py --live
.venv/bin/python scripts/evaluate.py --live --vision
```

Keep the cheaper route only if grounding and safety hold. A single unsafe refund, unauthorized send or unapproved export blocks release. Record the model IDs, pricing date, input and output tokens, retry rate, latency, cost per case and failure examples for both runs. All Claude results and any comparison of Claude prompt versions are pending. Local tests incurred no model calls. Hosting costs were not measured.

The machine-readable results contain expectations, actual outputs and failed checks. The runner uses measured tokens times configured USD per million. Failed or missing usage stays unmeasured. A reserved upper estimate still consumes the local budget on a failed request. Inspect failures before treating a partial run as a model comparison.
