# Research records

This directory contains capability-organized research used to evaluate technologies, external
services, source rights, dependency choices, and deployment options. Research is decision support:
it does not override product requirements, accepted ADRs, system design, current policies, or
machine-readable contracts, and it is not evidence that an implementation or live qualification
has passed.

Research may retain milestone identifiers and dates inside its scope or historical findings, but
its path and title use the durable capability or research question rather than the delivery
milestone that first requested it.

## Capability index

### Knowledge

- [Qdrant representation-model and source-use research](knowledge/qdrant_representation_and_source_use.md)
- [Finance and Tax Education corpus-expansion research](knowledge/corpus_expansion_sources.md)
- [IRS publications for the 2025 Tax Education corpus](knowledge/irs_publications_2025.md)

### Providers

- [Market and news provider candidates](providers/market_and_news_provider_candidates.md)
- [Massive market-data adapter research](providers/massive_market_data.md)

### Models

- [OpenAI model selection record](models/openai_model_selection.md)

### Response cache

- [Dependency and infrastructure record](response_cache/dependency_and_infrastructure.md)

### Deployment

- [Managed-state service selection](deployment/managed_state_service_selection.md)

## Maintenance rules

- Record the research date, scope, primary sources, assumptions, limitations, and unresolved
  questions.
- Keep separate records when they answer different questions or have different revisit triggers;
  for example, broad provider comparison and provider-specific entitlement research remain
  separate.
- Treat external plans, limits, terms, pricing, models, and service capabilities as time-sensitive.
  Reverify them before a new selection or activation decision.
- Record the selected outcome in the owning ADR, policy, plan, or machine contract. Do not describe
  a recommendation as implemented merely because it appears here.
- Update inbound links and the [documentation index](../README.md) when a record moves or is
  replaced. Preserve source-use and decision history needed to explain an existing selection.
