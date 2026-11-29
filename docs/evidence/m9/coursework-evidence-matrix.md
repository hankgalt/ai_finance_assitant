# M9 coursework and product evidence matrix

Date: 2026-10-31

The acceptance definitions and transcribed source mapping used by this completed matrix are
preserved in the [historical coursework baseline](coursework-acceptance-baseline.md).

| Criterion | Evidence | Demonstration step | Status |
|---|---|---|---|
| CA-01 — six agents | `docs/plans/005_M4_langgraph_orchestration_and_all_six_agents.md`; `backend/tests/test_agents.py` | Route single-domain cases and one collaboration | Pass |
| CA-02 — LangGraph/persistence | `backend/tests/test_workflow.py`; `backend/tests/test_workflow_application.py` | Portfolio context follow-up and Inspector route | Pass |
| CA-03 — attributed RAG | M1 manifests/evaluations; `backend/tests/test_knowledge_pipeline.py` | Finance and Tax citations | Pass |
| CA-04 — corpus count | Finance 106 points; Tax 6,295 points; immutable manifests | Show active manifests and explain non-gamed chunks | Pass, exceeds 100 records |
| CA-05 — market integration | `docs/plans/004_M3_external_market_and_news_integrations.md`; provider adapter/live-marker tests | Synthetic quote; optional preflighted live quote | Pass |
| CA-06 — responsive web UI | `docs/plans/008_M6_react_product_experiences.md`; `frontend/e2e/product-experiences.spec.ts` | Assistant, Portfolio, Market, Goal, History | Pass |
| CA-07 — Portfolio analysis | M2 report/tests; `examples/portfolios/manifest.v1.json` | Import balanced JSON and verify totals/coverage | Pass |
| CA-08 — Goal projection | M2 report; `backend/tests/test_goal_projection.py` | Compare two visible scenarios | Pass |
| CA-09 — dated news | M3/M4 reports; provider and agent tests | Show attributed synthetic news | Pass |
| CA-10 — Tax education | Tax manifest; tax-year/filter/citation tests | Pension/annuity 2025 question | Pass |
| CA-11 — quality/fallbacks | M8 qualification, threat model, coverage, operator runbook | Show partial/unavailable path and correlation | Pass |
| CA-12 — runnable package/demo | Clean-start record, sample guide, benchmark and demo script | Execute the eight-minute credential-free script | Pass |
| CA-13 — read-only MCP | MCP client record and `backend/tests/test_mcp_adapter.py` | External stdio list/invoke | Pass |

Product PR-001 through PR-015 mappings are machine-checked in
`backend/data/qualification/release-manifest.v1.json`. Every referenced evidence path exists, the
M8 qualification report passes, sample checksums reproduce, and the MCP surface declares no
mutation tools.

## Coverage and substitution statement

As of 2026-11-05, backend coverage is 91.55%. Frontend V8 coverage, measured across every
application module, is 93.85% lines, 92.98% statements, 92.40% functions, and 78.53% branches. Both
suites meet the transcribed 90% “Excellent” target by lines and statements; frontend branch
coverage does not. See the [coverage report](../m8/coverage.md). Risk-critical arithmetic, access, redaction, and event
truth retain specific behavioral gates independent of aggregate coverage.

React replaces the named Streamlit option and Qdrant replaces FAISS for the reasons in the
developer guide. The implementation demonstrates the required behaviors but does not claim that
the external instructor has pre-approved grading equivalence. The repository follows the stricter
interpretation that CA-13 is required.
