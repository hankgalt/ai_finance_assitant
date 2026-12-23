# Private-demo operator runbook

## Release boundary

Operate this release only for the owner and approved viewers on a controlled machine. Bind services
to loopback. Do not expose local SQLite, unauthenticated Qdrant, Redis, Vite, FastAPI, or the MCP
stdio process to a public network.

## Select one provider mode before startup

| Mode | Model | Market/news | Intended use |
|---|---|---|---|
| Credential-free | deterministic fake | synthetic fixtures | reproducible demo, CI, outage fallback |
| Live model only | OpenAI `gpt-6.1-sol` | synthetic fixtures | selected-model Assistant demo |
| Live providers | configured OpenAI or fake | selected Alpha Vantage/Massive + Tavily | owner-only quota-bounded provider demo |

Use the credential-free mode unless a live journey has explicit account terms, credentials, and a
request budget. Never silently switch market providers inside a Run. Massive individual-plan data
remains owner-only unless separately approved commercial display rights cover the audience.

## Preflight

1. Compare `.env.example` with `backend/.env`; never commit secrets.
2. Run `docker compose config --quiet`, `make qdrant-up`, `make response-cache-up`, and `make
   knowledge-validate`.
3. Start the backend and verify `/api/health/live` and `/api/health/ready` return HTTP 200.
4. Start the frontend and verify the credential-free sample journey before any optional live call.
5. For live providers run `make provider-live-check`; it uses only explicitly marked tests.
6. For a live model run `make model-live-check`; inspect the configured project and privacy flags.

## Request budgets and cache assumptions

- Application model budget: at most eight attempts per Run; the standard single-domain path uses a
  routing call plus one specialist call. A multi-agent path adds selected specialists and bounded
  synthesis within that ceiling.
- Provider smoke test ceiling: at most three requests to the selected market provider and one to
  Tavily.
- Application provider budgets: five market requests and three news requests per Run.
- Redis response cache: only public Finance/Tax RAG requests are eligible. `shadow` measures
  candidates without serving them; `serving` may return only an approved evidence/version-bound
  match at or above `0.92`. Portfolio, Market, News, Goal, multi-agent, context-bearing, and
  checkpoint-dependent requests bypass it.
- The demo script's credential-free alternative makes zero external model/provider requests.

Redis is intentionally configured without RDB/AOF persistence. A container restart normally
retains the running container's memory, while container recreation, volume-independent replacement,
or eviction clears entries. Cache loss is safe: it increases latency but does not remove source or
application records.

## Observability

`AIFA_OBSERVABILITY_MODE=disabled|in_memory|opentelemetry` controls the vendor-neutral adapter.
RunEvents stored by the application remain the Inspector authority in every mode.

- **Disabled:** no operational spans/metrics are emitted; RunEvents still exist.
- **In-memory:** tests and local inspection only.
- **OpenTelemetry:** set export false for local no-network instrumentation, or start the loopback
  Collector with `make observability-up` and deliberately set export true.

Only allow-listed bounded attributes are exported. Raw prompts, generated answers, credentials,
holdings, provider payloads, and unbounded Session/Run identifiers are excluded. Sampling and
retention after an external Collector are deployment-owned and must be reviewed before export.

LangSmith is optional for LangGraph/model traces. Set `AIFA_LANGSMITH_TRACING_ENABLED=true`,
`LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, and `LANGSMITH_PROJECT` only after approving vendor
retention. Inputs and outputs remain hidden. `LANGSMITH_PROJECT` selects the destination; it does
not rename the product's root workflow span. If LangSmith or OTLP is unavailable, the Run continues
and telemetry is labeled unavailable rather than fabricated.

Troubleshoot by copying the visible trace correlation identifier, locating the RunEvents first,
then correlating backend logs, OpenTelemetry spans, and optional LangSmith traces. A missing external
span never overrides the recorded event timeline.

## Release qualification

1. Use `.test.env`; never point release qualification at `backend/.env`.
2. Start the required local dependencies with
   `docker compose up -d qdrant redis-response-cache`.
3. Run `make m8-check`. The fixed runner strips application, model, provider, and tracing
   environment variables, then runs backend, frontend, browser, Qdrant, and Redis checks.
4. Read `backend/artifacts/release/qualification-report.v1.json`. A nonzero command is expected
   while a critical check fails, evidence is missing, or human review remains pending.
5. Stop the local dependencies when no longer needed with
   `docker compose stop qdrant redis-response-cache`.

## App Platform Candidate qualification and dirty diagnostics

This is an M12 Candidate gate, not the historical M11 private-demo Release Qualification above.
After Finance prepares the exact non-`main` credential-free or live Candidate, App Platform
registers its complete `web` and `api` handoff, `make app-platform-registration-verify` passes and
creates or reuses the profile-specific local Application Activation Record, and the durable owner
exists, run:

```bash
make app-platform-candidate-qualify \
  DEPLOYMENT_ID=<candidate-deployment-id> \
  APPS_PLATFORM_REPOSITORY=<absolute-app-platform-checkout>
```

Approve only after confirming the displayed deployment, staging route, immutable profile,
persistence disposition, and—when live—the selected providers, request budgets, and bounded quota
use. Complete Google authentication in the opened Chrome window as the retained Finance owner.
The operator proves exact source/registration/target/runtime posture, anonymous and direct-origin
denial, complete-set detachment refusal, owner identity, both route mounts, critical product
journeys, accessibility, and synthetic-state cleanup. Live mode additionally proves the successful
capability activation, exact enabled secret versions and runtime grants, current rights/budgets,
model/market/news readiness, measured model usage, live market provenance, attributed news,
RunEvent redaction, and payload exclusion. It rereads the active generation, both targets, runtime
cleanup, and live capability after the journey and writes one private immutable result only if
every Candidate gate still passes.

A dirty transaction uses the same command and journey, reports `diagnostic_passed` only after the
same checks and cleanup, and never creates `qualification/candidate-result.v1.json`. It satisfies no
Candidate or production baseline.

The operator performs no infrastructure apply, App Platform mutation, provider-profile change,
owner creation, rollback, restoration, detachment, or destruction. Do not use
`make qualify-private-demo` for M12; that wrapper remains the completed M11/IAP flow. An interrupted
or failed run has no success record and may be rerun after resolving the bounded failure. A
successful exact rerun reports `unchanged` without opening another browser.

## App Platform accepted-main live staging Release qualification

After the exact clean Finance `main` source is deployed with `QUALIFICATION_KIND=release`, require
an accepted and qualified App Platform Integration Bundle, register the complete handoff, and run
`app-platform-registration-verify` for that same Release transaction. Then run:

```bash
make app-platform-release-qualify \
  DEPLOYMENT_ID=<release-deployment-id> \
  APPS_PLATFORM_REPOSITORY=<absolute-app-platform-checkout>
```

The operator accepts only the immutable `release` transaction with the complete
`live/openai_live` profile. Confirm the displayed Finance source, accepted App Platform source,
bundle digest, attachment revision, provider selections, budgets, quota effects, and immutable
Release persistence. Complete the owner-authenticated Chrome journey. The operator freshly
rebinds registration, both targets, the Live Provider Capability, exact secret versions and IAM,
rights and budgets, knowledge/schema evidence, product parity, privacy/redaction, accessibility,
and synthetic-state cleanup before writing owner-private
`qualification/release-result.v1.json`. It never consumes a Candidate result as Release evidence.

This command does not invoke App Platform `platform-qualify`, change the active Registration
Generation, or prove rollback/restoration. Those lifecycle operations are separately gated by
M13.1. A failed or interrupted run writes no Release result; an exact successful replay returns the
existing immutable result as `unchanged`.

## Failure triage

- **Qdrant unavailable or incompatible:** keep runtime retrieval unavailable; never regenerate or
  activate collections at startup. Check container health, alias, payload schema, and pinned-model
  metadata, then rerun the integration test before restoring the application.
- **Redis unavailable or corrupt:** response caching must bypass and the workflow must continue.
  Keep semantic mode `shadow` or disable the adapter. Purge the local index only through the
  configured administrative interface or by recreating the non-persistent local service.
- **SQLite migration or restart:** copy the local database before manual repair. A newer schema is
  a hard startup failure. Do not delete a Session except through archive followed by separately
  confirmed permanent deletion.
- **Provider quota, authentication, or malformed payload:** preserve the typed unavailable or
  partial state. Never switch silently to synthetic data. Select another approved adapter
  explicitly only when the provider policy permits it.
- **Collector or LangSmith outage:** product execution and RunEvent persistence continue. Use an
  explicit trace-unavailable state and do not retry exporters on the critical request path.
- **Browser/API correlation gap:** use the returned execution and trace identifiers to reconcile
  the browser request, FastAPI span, optional LangSmith root, and authoritative RunEvents. Never
  infer missing events from the final answer.

## Data lifecycle and rollback

Clearing an Active Session archives it. Permanent deletion is available only for an Archived
Session and cascades its defined artifacts/checkpoint. Portfolio deletion removes that Portfolio
and snapshots. Local retention settings run during startup.

Administrative provider-cache or response-cache purge requires the configured local admin token.
Session archival and permanent deletion purge the Session response-cache namespace and checkpoint
state. Original uploaded bytes are never retained by the import result. Knowledge collections and
source provenance are independent of user-data deletion.

For application rollback, stop the processes, restore the previous code and lockfiles, and restart;
the schema guard refuses a database newer than the configured expected version. Before a database
change, copy the SQLite file while the app is stopped. For knowledge rollback, use the M1 alias
rollback record/CLI so aliases move atomically to a compatible ready collection. For response-cache
rollback, set semantic mode to `shadow` or adapter to `disabled`; deleting cache data is not needed.

Never use a code rollback to imply database downgrade support. If the schema is incompatible,
restore a matching disposable-demo backup or move the old file aside and start a new local store.
