# Persistence and API evidence

- `backend/artifacts/quality/api-persistence-test-results.json` records the exact focused, backend, frontend, and Collector-config gates.
- `migration-record.v1.json` records application schema versions 1–3 and the durable table set.
- `sse-replay-transcript.v1.json` records an actual credential-free Run, frame order, and replay
  cursor result without copying the full event payloads.
- `lifecycle-isolation.v1.json` maps restart, archive, expiry, deletion, idempotency, and Session-isolation
  assertions to their tests.
- `provider-cache-transcript.v1.json` records provider-call counts and durable range behavior.
- `backend/artifacts/observability/trace-correlation-sample.v1.json` records the deterministic W3C correlation assertion.
- `backend/artifacts/observability/metric-inventory.v1.json` lists implemented bounded measurements and attributes.
- `security-lifecycle.v1.json` records local retention, rights gating, and deployment limits.
- `managed-postgresql-qualification.v1.json` records real-PostgreSQL restart, isolation,
  interrupted-Run, scheduled-retention, readiness, and least-privilege adapter evidence without
  claiming Cloud SQL backup/PITR qualification.

The authoritative interface manifest is `contracts/api/public-http.v1.json`. The Collector
configuration is `ops/otel-collector.yaml`; delivery history and limitations are in
`docs/plans/007_M5_fastapi_integration_and_persistence.md`.
