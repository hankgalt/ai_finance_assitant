# Provider activation policy

Version: `provider-policy-v7`

Status: Credential-free pre-live posture qualified; historical M11 owner-only live posture
qualified; M12 durable live capability and deployment-profile transitions planned

Decision: ADR-024, ADR-025

This document is the current provider-mode, execution, rights, privacy, and activation policy for PR-004, PR-006, and PR-014. It includes the historical M3 qualification posture and later approved owner-only activation. It does not grant data rights or replace the terms of an exact provider account.

## Selected adapters and modes

| Mode | MarketDataProvider | NewsProvider | Intended use |
| --- | --- | --- | --- |
| `credential_free` | `FakeMarketDataProvider` | `FakeNewsProvider` | CI, local development, and bounded pre-live qualification only |
| `live` + `alpha_vantage` | `AlphaVantageMarketDataProvider` | `TavilyNewsProvider` | Conditional private demonstration after the activation gate passes |
| `live` + `massive` | `MassiveMarketDataProvider` | `TavilyNewsProvider` | Owner-only testing, or a shared demonstration covered by approved Business/commercial rights |

`AIFA_PROVIDER_MODE=credential_free|live` selects the provider bundle and
`AIFA_MODEL_MODE=credential_free|openai_live` currently selects the model adapter.
`AIFA_MARKET_DATA_PROVIDER=alpha_vantage|massive` selects the live market adapter. A
`credential_free` Deployment Environment Profile requires both mode selectors to equal
`credential_free`. A `live` profile requires provider mode `live`, one supported live model mode,
Tavily news, and exactly one selected market adapter: Alpha Vantage or Massive. It does not activate
or require both market adapters. `ProviderBundle` rejects mixed live/synthetic modes. Each selected
live adapter additionally requires its explicit `AIFA_*_TERMS_APPROVED=true`
activation flag; setting the flag records an operator decision but does not itself create legal
rights. Missing credentials or another required live input, an unapproved flag, an open circuit,
or insufficient request budget makes the complete live profile not ready and prevents deployment
or a call; it is not an optional provider difference and does not silently select fake data or
another live provider. The M4 workflow must create one bundle per Run and retain its mode and
actual providers in RunEvents.

That process-wide selection describes the current adapter implementation. Under ADR-036, M12
installs one durable Live Provider Capability and later Application Releases require that
capability. M12 through M14 remain owner-only: Platform Membership is restricted to the intended
owner, Finance requires the retained active owner Principal, and that owner receives the complete
implemented feature set. The current application neither enforces per-feature entitlements nor
hides features by Principal. A future Feature Entitlement applies only to market-data-backed
features; model and news access do not use it. That permission and broader Principal admission
require future authority and are not M12, M13, or M14 implementation or qualification gates.
Credential-free synthetic data is never an automatic fallback for a failed live provider.

Alpha Vantage supplies symbol search, `GLOBAL_QUOTE`, and compact `TIME_SERIES_DAILY`. Massive supplies ticker search, the previous-day aggregate, and unadjusted one-day aggregate ranges. Both quote paths are labeled end-of-day. Daily bars are historical unless Massive returns HTTP 200 with a body status of `DELAYED` and schema-valid bars; that is a successful delayed result and remains labeled `delayed` in provenance. Currency comes from the validated request when the price response does not establish it. Daily-bar volume is a bounded nonnegative Decimal because Massive's documented numeric `v` field can contain fractional values; adapters never truncate it. Massive authentication uses an authorization header rather than a URL query value. Tavily uses Search with `topic=finance`, basic depth, a maximum of ten results, an explicit date window, `include_answer=false`, and `include_raw_content=false`. It preserves article URL/host attribution and treats `published_date` as a provider estimate, not publisher-confirmed fact.

## Bounded execution policy

| Operation | Timeout | Attempts | Cache TTL | Stale-on-error window |
| --- | ---: | ---: | ---: | ---: |
| Alpha Vantage symbol search | 5 s | 2 | 24 h | 7 d |
| Alpha Vantage end-of-day quote | 5 s | 2 | 5 min | 1 h |
| Alpha Vantage raw daily history | 8 s | 2 | 6 h | 24 h |
| Massive ticker search | 5 s | 2 | 24 h | 7 d |
| Massive previous-day quote | 5 s | 2 | 5 min | 1 h |
| Massive raw daily history | 8 s | 2 | 6 h | 24 h |
| Tavily finance-news discovery | 8 s | 2 | 15 min | 1 h |

Default private-demo workflow budgets are five selected-market requests and three Tavily requests. The application builds one provider bundle per backend process. Its rolling rate window (`AIFA_MARKET_PROVIDER_REQUESTS_PER_MINUTE`, default 5; `AIFA_NEWS_PROVIDER_REQUESTS_PER_MINUTE`, default 10), quote cache, and circuit are shared by every chat Run, Market page request, and MCP tool call. A request beyond the window fails fast with a retry time rather than waiting. The request budget applies per operation: each chat Run, Market page request, and MCP call opens its own budget scope. Neither control is a daily quota guard. Default local rate bounds are five Alpha Vantage or Massive requests/minute and ten Tavily requests/minute, with at most two concurrent calls per adapter and 128 in-memory cache entries. These conservative application bounds do not override a lower provider/account limit. A demo owner must configure lower values when the account entitlement is lower.

The approved deployed owner-only profile raises the Tavily per-Run budget to five while retaining
ten requests per minute; Massive remains five requests per operation and five requests per minute.
The profile is fixed in the workload contract rather than selected by the browser. Massive uses the
owner's Stocks Basic personal account and cannot be displayed to viewers or redistributed. Tavily
uses the Researcher plan for minimized public finance-news discovery with pay-as-you-go disabled.
The deployed durable provider cache is disabled; the existing bounded process-local quote/news
caches remain part of adapter behavior and are not a retained shared provider-data store.

Timeouts and 5xx failures may receive one bounded retry using exponential full jitter. Alpha Vantage HTTP 429 may use a bounded provider `Retry-After`; Massive HTTP 429 is not immediately retried because its public documentation does not establish a dependable reset header. Authentication, authorization, invalid request/symbol, malformed payload, local budget exhaustion, and plan exhaustion are not retried as transient failures. Alpha Vantage HTTP-200 `Note`/`Information` limit responses are likewise non-retryable because they can represent daily or plan exhaustion. A Massive aggregate body status of `DELAYED` is not an error when its bars pass the normal schema and range validation; other non-`OK` statuses remain safe typed failures. Three consecutive retryable failures open the default circuit for 30 seconds. A stale cache result is returned only within the stated stale-on-error window and retains its original retrieval/data timestamp, cache age, failure cause, and stale warning. Otherwise the result is unavailable.

There is no automatic cross-provider fallback. Alpha Vantage and Massive are separately selected and separately entitlement-gated; a failure never combines their quote sets within one Run. Credential-free mode is also an explicit pre-Run selection, not a mid-Run fallback.

## Rights, privacy, and activation gate

The committed JSON files under `backend/data/providers/` are hand-authored, shape-equivalent synthetic fixtures. They are not captured provider payloads. yfinance is not an adapter because Apache-2.0 licensing of its code does not grant product rights to Yahoo Finance data. Massive's individual terms allow only the subscribing owner's personal use and do not permit showing its market data to testers, viewers, or other users; those cases require approved Business/commercial rights. See [the official-source Massive research](../research/providers/massive_market_data.md).

Before live mode may be called, record for each exact provider account:

1. permission for the controlled private demonstration and whether any organizational/commercial use is included;
2. permitted display, derived calculations, attribution, cache duration, persistent storage, fixtures, and redistribution;
3. enabled endpoints, asset coverage, realtime/delayed/end-of-day entitlement, timestamps, and adjustments;
4. account request/day, request/minute, monthly credit, concurrency, overage, and cost ceiling;
5. secret owner/rotation and a privacy review of outbound fields;
6. a declared demo call plan with headroom below every applicable limit.

The Tavily query must contain public topics/security symbols only. An authorized `NewsAgentContext` supplies an explicit public query and bounded window. For a context-free Assistant request containing an uppercase ticker, News Synthesis constructs a minimized `<TICKER> company financial news` query. A routed request that explicitly asks for broad finance, financial, market, business, economic, or investing news uses the fixed minimized query `latest financial news`; it never forwards the raw user message. Both context-free shapes label a seven-day default window. Without an approved safe shape the agent clarifies before calling Tavily. Portfolio rows, positions, account identifiers, transactions, payment-card data, tax data, user prompts containing financial context, and credentials must not be sent. Returned links/snippets remain untrusted third-party data and require source attribution; Tavily discovery does not confer republication rights. Massive credentials are sent only in the authorization header, and no captured market payload is committed.

No live call was made for M3 qualification because account-specific credentials and approvals were not available. The live-mode transcript therefore proves safe preflight refusal and zero external calls. This is within budget but is not evidence that live access, latency, data quality, or public-production rights are operational.

M11 later records the exact owner approval and implements the staging activation at
`contracts/providers/live-mode.v1.json`. That later repository and live-deployment state does not
supersede the historical M3 result. The merged-main M11 activation for revision
`9f9c9c88b15139ebb19ed93dd76f8510ea5f9b20` subsequently recorded Massive provenance and Tavily
attribution without retaining their payloads, qualifying only the approved owner-only posture.
Credential-free remains the default and rollback target.

M12 does not inherit that live result. App Platform staging adoption first qualified one exact
owner-only Credential-Free Qualification Posture. M12-W6 then installs the new Finance project's
Live Provider Capability from current account rights, positive numeric Secret Manager versions,
IAM, budgets, adapter configuration, and outbound-data policy; deploys and qualifies a live-enabled
Candidate; and leaves `live` as the desired staging profile. M12-W7 qualifies one live-enabled
accepted `main` Application Release. A later explicit deployment may select `credential_free` and
detach live configuration, secret references, and runtime access while retaining reusable provider
capability; it is a new immutable deployment transaction, not request-time fallback. Re-entering
`live` requires complete current capability readback.

The deployment operator resolves its profile from an explicitly supplied single profile value,
compatible `AIFA_PROVIDER_MODE`/`AIFA_MODEL_MODE` selectors in `.env/.finance.env`, and prompts for
any unresolved value. A supplied selector is a constraint and cannot be contradicted by the profile
parameter or prompt. Credential-free provider or model mode forces the other selector to
`credential_free`; live provider mode requires a prompted supported live model mode when missing,
and a supported live model mode forces provider mode `live`. Contradictory pairs fail. When neither
selector exists, a negative or empty live-mode answer selects the credential-free pair.

Live selection resolves every selector with more than one supported value, chooses exactly one of
Alpha Vantage or Massive, and requires the complete selected model, market, and Tavily configuration
and inputs. The operator displays the complete derived environment and asset/binding effects and
obtains final approval before the immutable Deployment Intent becomes authoritative. Broader
Principal admission, market-data Feature Entitlements, per-Principal budgets and caches, and
market-feature qualification remain separately gated future work outside M12 through M14.

## Opt-in live account qualification

Tests marked `live_provider` are excluded by the default Pytest configuration and by all ordinary repository gates. After both credentials and explicit terms-approval flags are configured in the ignored `backend/.env`, run:

~~~bash
make provider-live-check
~~~

The explicit target enables the external-call gate and live mode, then uses `AIFA_MARKET_DATA_PROVIDER` to select Alpha Vantage or Massive. It performs at most three selected-market requests—symbol search, one end-of-day quote, and one 30-day daily-history request—and one bounded Tavily finance-news search. Each market operation is validated before the next request, so the test stops consuming market quota after the first failed operation. The Massive history window ends before the current Eastern date because Basic current-day data is unavailable until after midnight ET. Missing credentials, unapproved terms, readiness failure, authentication failure, quota/entitlement failure, contract drift, or malformed normalized results fail the explicit run. Application log formatting redacts query-string credentials and authorization values, and the test does not save raw responses. Repeated execution consumes fresh provider quota because the cache is process-local.

## Known limitations

- The cache and circuit are process-local and non-durable. M5 owns any persistent implementation and deletion policy.
- Alpha Vantage compact daily history may not cover a requested long window; an empty or partial bounded series remains explicit. Adjusted history and realtime/delayed U.S. data are not enabled.
- The Alpha Vantage quote/daily responses used here do not independently verify currency, exchange timezone, corporate-action adjustment, or identifier identity beyond the resolved symbol.
- Massive Basic is documented as end-of-day, five requests/minute, and two years of history, but the omission of a published daily cap is not a contractual guarantee. Current-day bars can return 403 until after midnight ET on Basic; an account entitled to delayed current-day aggregates can instead return schema-valid bars with body status `DELAYED`, which the application visibly preserves. Individual-plan data cannot be displayed to other people.
- Tavily publication dates can be estimated or missing. Source article facts and publication metadata are not independently fetched or verified in M3.
- Provider code is not yet reachable through REST or agents. M4 consumes the ports and emits measured provider RunEvents; M5/M6 own API/UI exposure.
- Live network and account-entitlement qualification remains incomplete and must be repeated after Alpha Vantage quota is available and the exact account rights are recorded. A future public release requires a separate commercial-rights decision.
