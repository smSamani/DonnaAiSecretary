# Evaluation release gate

An isolated Gemini 3.5 Flash-Lite smoke test has passed, including actual embeddings and one Persian retrieval. Current offline suite verifies wiring, not full model quality. Before deployment, create a separate synthetic database with cases whose names, aliases, roles and events intentionally collide. Label expected target IDs and queries in Persian, Finglish and English (explicit name, ambiguous role, paraphrase, unrelated query, reply reference, near duplicate), with query-level ground truth independent of model output.

Measure exact-match precision/recall, Recall@3 and MRR of hybrid retrieval, wrong-case rate and abstention rate. Compare lexical-only against dense-only and hybrid. A wrong-case write must be zero in deterministic tests; all fuzzy cases need clarification before changes. Evaluate time parsing against timezone-aware fixtures, follow-up extraction completeness, approval-card fidelity, stale and repeated callbacks, prompt injection in job descriptions, and absence of tenant data leakage.

Live evaluation only after confirming credits and user authorization. GPT-6 Luna and text-embedding-3-small should use a separate isolated API project and test fixtures (never actual job data), no automatic paid recharge, conservative estimate cap $1. Log input/output tokens and estimated cost separately from actual billing; stop when cap reached. Test Telegram with an isolated bot and test chat only. No production traffic.

## First labelled synthetic retrieval benchmark — 2026-12-03 UTC

Corpus: 120 cases, 120 interview/follow-up events and 120 completed reminders, all fictional. Event/case timestamps were backdated on the disposable database. Actual Gemini embedding vectors, 768 dimensions. Twenty-four labelled case/event queries (12 English, 9 Persian, 3 Finglish) and four labelled reminder queries; the target was assigned before retrieval.

| Retriever | Recall@1 | Recall@3 | MRR |
|---|---:|---:|---:|
| Hybrid | 23/24 | 24/24 | 0.972 |
| Dense | 24/24 | 24/24 | 1.000 |
| Lexical | 14/24 | 14/24 | 0.583 |

Hybrid by language: English 12/12 at rank 1; Persian 9/9; Finglish 2/3 at rank 1 and 3/3 within top 3. The initial run exposed a missing reminder index. After adding historical and standalone reminder evidence, the same case/event scores held; all four reminder questions returned the actual reminder source first (not only the associated case). Estimated embedding cost of second run USD 0.00953 at configured paid-rate estimate, not a billing statement. Reports in evals/pre-reminder-index-report.json and evals/retrieval-report.json. No user data or API secrets in corpus/reports. These are development findings, not generalisation claims; expand to hard near-duplicates and adversarially ambiguous/conflicting retrieval cases before release. Actual Telegram dialogue behavior still needs E2E.

Reproduction: explicit operator opt-in (`DONNA_LIVE_SMOKE=yes`), inject a Gemini key in process, and set `DONNA_TEST_DATABASE_URL` to a fresh disposable PostgreSQL/pgvector database named donna_v2_test; run `.venv/bin/python evals/retrieval_live.py`. Never point at real data.

## Larger hard-negative stress iteration

1000 synthetic cases, 1000 historical events, 1000 historical reminders (3000 genuine vectors), with sixty near-duplicate cases sharing closely related names and topics. 36 labelled case/event queries and 4 reminder-evidence queries. The domain writer populated fixture data; this is separate from the approval test suite. Initial test exposed an approximate-search/fusion weakness and a cross-lingual miss after new-case indexing. Changed retrieval to exact tenant-first vector sorting for personal-scale memory, increased dense weight, and prioritized explicitly matched names. The same synthetic benchmark was rerun:

| Metric | Before | After |
|---|---:|---:|
| Hybrid Recall@1 | 30/36 | 35/36 |
| Hybrid Recall@3 | 34/36 | 36/36 |
| Hybrid MRR | .894 | .986 |
| Reminder source Recall@1 | 4/4 | 4/4 |
| New cross-lingual case rank | missing | 1 |
| Updated case rank | 1 | 1 |

Incremental indexing after editing one case and adding another: 3 newly embedded chunks, zero unembedded chunks; old event vectors unchanged. Ambiguous role resolution stayed ambiguous, and a second tenant returned no results. The larger run took ~125s including indexing and queries; estimated cost $0.07873 per run (not invoice). A synthetic-only vector DB dump enables offline ranking regression and avoids full re-embedding. Keep its filename out of Git by default; generated data is not evidence of real performance. Test corpus/hard negatives are development fixtures, not an independently annotated holdout. Next gate: more diverse adversarial ambiguity, independently selected holdout, answer grounding/recency across conversations and actual Telegram E2E.

Research references: Chan et al., [Cache-Augmented Generation](https://arxiv.org/abs/2412.15605) (2024); [Retrieval-Aware Robustness Evaluation](https://www.cs.cmu.edu/~sherryw/assets/pubs/2025-rare.pdf) (2025); Orynbek & Serek, [VERITAS temporal/conflict-aware retrieval](https://www.mdpi.com/2227-7080/14/12/803) (2026). These motivate temporal, ambiguity and preservation tests, not a claim that this implementation reproduces their methods.
