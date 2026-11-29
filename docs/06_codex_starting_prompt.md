# Codex implementation prompt — M0 foundation only

You are implementing **M0 only** for AI Finance Assistant, an extensible U.S.-focused financial education and analysis product. The capstone acceptance criteria are mandatory release evidence, not the product’s architectural identity.

## 1. Establish context before editing

1. Inspect the repository and preserve existing work.
2. Read [README.md](README.md), then the requirements, ADRs, system design, implementation plan, evaluation strategy, coursework acceptance criteria, and [root glossary](../GLOSSARY.md) in the index’s stated order. Read this prompt last.
3. Report any missing or contradictory authoritative document. Use the precedence in docs/README.md. For a safe reversible ambiguity, record the assumption; stop before editing when the ambiguity affects data loss, security posture, a public interface, or a hard-to-reverse technology choice.
4. Summarize the intended M0 changes and their PR/QR/ADR mapping in 5–10 lines.

Context is complete when every proposed change maps to the M0 deliverables and no later milestone behavior is included.

## 2. M0 outcome

The authoritative M0 outcome contract and actual delivery record are consolidated in the
[sequenced M0 plan](plans/000_M0_repository_dev_environ_and_contracts.md). This historical prompt
retains only the execution guardrails and stop conditions needed when reproducing M0 work.

## 3. Architecture guardrails

- FastAPI is the trust seam. The browser does not own access checks, financial calculations, provider credentials, provenance, orchestration, or durable state.
- Qdrant is the persistent vector database. The separate M1 ingestion workflow builds and activates versioned Finance and Tax collections; application startup only validates existing collections. M0 does not implement ingestion.
- Exactly six agents exist in the product design: Finance Q&A, Portfolio Analysis, Market Analysis, Goal Planning, News Synthesizer, and Tax Education. Goal Planning and Market Analysis remain distinct. M0 defines identifiers/contracts only.
- Numerical portfolio, goal, and future cash-flow analysis belongs to deterministic Python modules. LLM arithmetic is never authoritative.
- CashFlowAnalysisService is a planned deterministic module, not a seventh agent. Its interface is reserved in M2, not built in M0.
- REST is authoritative for ordinary operations and final state; SSE begins in M5 after actual M4 instrumentation. Do not build a fake streaming server in M0.
- React Flow eventually renders captured RunEvents. It never orchestrates and never derives execution from a final response.
- Protect credentials, raw financial records, raw prompts, hidden reasoning, and sensitive tool payloads from logs, fixtures, traces, and UI.
- Label fixture, mock, stale, unavailable, and unmeasured data. Do not claim measured latency, cost, token usage, trace fidelity, accessibility conformance, security, or test results without evidence.
- Tests cross public interfaces and validate behavior, not the existence of files or dependencies.

## 4. Scope exclusions

M0 does not implement LangGraph workflows, working agents, Qdrant ingestion or collections, dense/sparse retrieval, portfolio file import, financial calculations, market/news/model providers, checkpoints, saved portfolios, production authentication, REST business resources, SSE, MCP, real Inspector instrumentation, cash-flow analysis, live APIs, or product dashboards.

Do not weaken product or coursework requirements to fit M0. Record later work in the M0 plan's consolidated delivery record without creating speculative modules.

## 5. Verification and stop condition

Run the repository’s actual formatting, linting, typechecking, unit/component tests, and local startup/health checks. Report the exact commands and unedited outcomes, including failures and skips. Do not install global software, use paid credentials, modify external services, or commit unless explicitly requested.

At completion, update the consolidated delivery record in the sequenced M0 plan, provide a concise changed-file summary, actual verification results, unresolved decisions, and the recommended M1 entry checks. **Stop after M0 and request architecture review before beginning M1.**
