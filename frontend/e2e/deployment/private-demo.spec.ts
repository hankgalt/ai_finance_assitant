import AxeBuilder from "@axe-core/playwright";
import {
  expect,
  test,
  type APIRequestContext,
  type APIResponse,
  type Page,
} from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { formatPrincipalLabel } from "../../src/app/identityPresentation";
import type { PrincipalView } from "../../src/types/contracts";

const targetPath = "/finance_assistant/";
const apiRoot = "/finance_assistant/api";
const targetOrigin =
  process.env.AIFA_DEPLOYMENT_TARGET_ORIGIN ?? "https://apps.comfforts.com";
const ownerEmail =
  process.env.AIFA_DEPLOYMENT_OWNER_EMAIL ?? "vtalwar.w@comfforts.com";
const identityMode = process.env.AIFA_DEPLOYMENT_IDENTITY_MODE ?? "iap";
const priorEvidenceCount = Number.parseInt(
  process.env.AIFA_PRIOR_EVIDENCE_COUNT ?? "5",
  10,
);
const enabled = process.env.AIFA_RUN_DEPLOYED_QUALIFICATION === "true";
const appPlatformCandidate =
  process.env.AIFA_APP_PLATFORM_CANDIDATE_QUALIFICATION === "true";
const providerMode =
  process.env.AIFA_DEPLOYMENT_PROVIDER_MODE ?? "credential_free";
const modelMode = process.env.AIFA_DEPLOYMENT_MODEL_MODE ?? "credential_free";
const marketProvider = process.env.AIFA_DEPLOYMENT_MARKET_PROVIDER ?? "";
const marketHistoryStartDate =
  process.env.AIFA_DEPLOYMENT_MARKET_START_DATE ?? "";
const marketHistoryEndDate = process.env.AIFA_DEPLOYMENT_MARKET_END_DATE ?? "";
const revision = process.env.AIFA_DEPLOYMENT_REVISION ?? "";
const evidencePath = process.env.AIFA_DEPLOYMENT_EVIDENCE_TEMP ?? "";
const priorEvidencePath = process.env.AIFA_PRIOR_EVIDENCE_FILE ?? "";
const portfolioFixture = fileURLToPath(
  new URL(
    "../../../backend/data/calculations/portfolio-import.valid.v1.json",
    import.meta.url,
  ),
);

type JsonObject = Record<string, unknown>;

interface DependencyCheck {
  name: string;
  status: string;
  expected: JsonObject;
}

interface HealthSummary {
  status: string;
  readiness: { status: string; checks: DependencyCheck[] };
}

interface SessionRecord {
  session_id: string;
  state: "active" | "archived";
}

interface RunResult {
  status: string;
  summary: string;
  selected_agent_ids: string[];
  agent_results: Array<{
    agent_id: string;
    evidence: Array<{ publisher: string; canonical_url: string }>;
  }>;
}

interface RunRecord {
  execution_id: string;
  request_message: string | null;
  status: string;
  result: RunResult | null;
}

interface RunList {
  items: RunRecord[];
}

interface RunEvent {
  event_id: string;
  sequence: number;
  event_type: string;
  status: string;
  usage: {
    availability: string;
    input_tokens: number | null;
    output_tokens: number | null;
    total_tokens: number | null;
    method: string | null;
  };
}

interface RunEventHistory {
  events: RunEvent[];
}

interface ImportedPortfolio {
  portfolio_id: string;
  label: string | null;
}

interface PortfolioSnapshot {
  snapshot_id: string;
}

interface PriorEvidence {
  path: string;
  sha256: string;
}

interface ProviderEnvelope {
  provider: string;
  mode: "credential_free" | "live";
  is_synthetic: boolean;
}

interface HistoricalResult {
  status: string;
  series: { bars: unknown[] } | null;
  provenance: ProviderEnvelope;
}

test.skip(
  !enabled,
  "Run only through a reviewed deployed-qualification operator entry point.",
);

function apiPath(path: string): string {
  return `${apiRoot}${path}`;
}

async function jsonResponse<T>(
  response: APIResponse,
  label: string,
): Promise<T> {
  expect(
    response.ok(),
    `${label}: unexpected HTTP status ${response.status()}`,
  ).toBeTruthy();
  return (await response.json()) as T;
}

async function expectNoSeriousAxeViolations(page: Page): Promise<void> {
  const scan = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa"])
    .analyze();
  expect(
    scan.violations.filter((item) =>
      ["critical", "serious"].includes(item.impact ?? ""),
    ),
  ).toEqual([]);
}

async function storedSessionId(
  page: Page,
  principalId: string,
): Promise<string | null> {
  return page.evaluate(({ key }) => window.localStorage.getItem(key), {
    key: `aifa.session.${principalId}`,
  });
}

async function cleanupSession(
  request: APIRequestContext,
  sessionId: string,
): Promise<boolean> {
  const current = await request.get(apiPath(`/v1/sessions/${sessionId}`));
  if (current.status() === 404) return true;
  if (!current.ok()) return false;
  const session = (await current.json()) as SessionRecord;
  if (session.state === "active") {
    const archived = await request.post(
      apiPath(`/v1/sessions/${sessionId}/archive`),
      {
        data: {},
      },
    );
    if (!archived.ok()) return false;
  }
  const deleted = await request.delete(apiPath(`/v1/sessions/${sessionId}`));
  return deleted.status() === 204 || deleted.status() === 404;
}

function containsSensitiveTelemetryKey(value: unknown): boolean {
  if (Array.isArray(value)) return value.some(containsSensitiveTelemetryKey);
  if (value === null || typeof value !== "object") return false;
  return Object.entries(value).some(
    ([key, child]) =>
      [
        "api_key",
        "credential",
        "holdings",
        "prompt",
        "provider_payload",
        "raw_response",
        "transactions",
      ].includes(key.toLowerCase()) || containsSensitiveTelemetryKey(child),
  );
}

test("qualifies the assembled App Platform runtime profile", async ({
  page,
  context,
}) => {
  expect(revision).toMatch(/^[0-9a-f]{40}$/);
  expect(evidencePath).not.toBe("");
  expect(["credential_free", "live"]).toContain(providerMode);
  expect(modelMode).toBe(
    providerMode === "live" ? "openai_live" : "credential_free",
  );
  if (providerMode === "live") {
    expect(["alpha_vantage", "massive"]).toContain(marketProvider);
  } else {
    expect(marketProvider).toBe("");
  }
  const priorEvidence = appPlatformCandidate
    ? []
    : (JSON.parse(readFileSync(priorEvidencePath, "utf8")) as PriorEvidence[]);
  if (!appPlatformCandidate) {
    expect(priorEvidencePath).not.toBe("");
    expect(priorEvidence).toHaveLength(priorEvidenceCount);
  }

  console.log(
    `Complete Google authentication${appPlatformCandidate ? " as the retained Finance owner" : ` as ${ownerEmail}`} in the opened Chrome window. ` +
      "The qualification resumes automatically after the application shell loads.",
  );
  await page.goto(targetPath, { waitUntil: "domcontentloaded" });
  const request = context.request;
  const createdSessions = new Set<string>();
  let principalId: string | null = null;
  let cleanupPassed = false;
  try {
    await expect(
      page.getByRole("heading", { name: "Ask, explore, decide" }),
    ).toBeVisible({ timeout: 5 * 60 * 1_000 });

    const identity = await jsonResponse<PrincipalView>(
      await request.get(apiPath("/v1/identity")),
      "owner identity",
    );
    principalId = identity.principal_id;
    expect(identity).toMatchObject({
      role: "owner",
      status: "active",
      identity_mode: identityMode,
    });
    if (!appPlatformCandidate) expect(identity.email).toBe(ownerEmail);

    const health = await jsonResponse<HealthSummary>(
      await request.get(apiPath("/health")),
      "managed readiness",
    );
    expect(health.status).toBe("ok");
    expect(health.readiness.status).toBe("ok");
    const checks = new Map(
      health.readiness.checks.map((check) => [check.name, check]),
    );
    for (const name of [
      "storage.postgresql",
      identityMode === "app_platform"
        ? "security.app_platform_identity"
        : "security.iap_identity",
      "provider.model",
      "provider.market",
      "provider.news",
      "provider_cache.rights",
      "response_cache.redis",
      "qdrant.finance_education",
      "qdrant.tax_education",
    ]) {
      expect(checks.get(name)?.status, `${name} readiness`).toBe("ready");
    }
    expect(checks.get("provider.model")?.expected.mode).toBe(modelMode);
    expect(checks.get("provider.market")?.expected.mode).toBe(providerMode);
    expect(checks.get("provider.news")?.expected.mode).toBe(providerMode);
    if (providerMode === "live") {
      expect(checks.get("provider.model")?.expected.provider).toBe("openai");
      expect(checks.get("provider.market")?.expected.provider).toBe(
        marketProvider,
      );
      expect(checks.get("provider.news")?.expected.provider).toBe("tavily");
      expect(checks.get("provider_cache.rights")?.expected.audience).toBe(
        "owner_only",
      );
    }
    expect(checks.get("qdrant.finance_education")?.expected.active_alias).toBe(
      "finance_education_active",
    );
    expect(checks.get("qdrant.tax_education")?.expected.active_alias).toBe(
      "tax_education_active",
    );

    await expect(page.getByText(formatPrincipalLabel(identity))).toBeVisible();
    await expectNoSeriousAxeViolations(page);

    await expect
      .poll(() => storedSessionId(page, identity.principal_id))
      .not.toBeNull();
    const initialSessionId = await storedSessionId(page, identity.principal_id);
    expect(initialSessionId).not.toBeNull();
    createdSessions.add(initialSessionId!);

    const label = `Qualification ${revision.slice(0, 8)}`;
    const qualificationSession = await jsonResponse<SessionRecord>(
      await request.post(apiPath("/v1/sessions"), { data: { label } }),
      "qualification Session creation",
    );
    createdSessions.add(qualificationSession.session_id);
    await page.evaluate(
      ({ key, value }) => window.localStorage.setItem(key, value),
      {
        key: `aifa.session.${identity.principal_id}`,
        value: qualificationSession.session_id,
      },
    );
    await page.reload();
    await expect(
      page.getByRole("heading", { name: "Ask, explore, decide" }),
    ).toBeVisible();

    const qualificationMessage =
      providerMode === "live"
        ? "Summarize the latest IBM company financial news."
        : "What is an ETF?";
    await page
      .getByLabel("Message the finance assistant")
      .fill(qualificationMessage);
    await page.getByRole("button", { name: "Send message" }).click();
    if (providerMode === "credential_free") {
      await expect(
        page.getByText(
          "Educational explanation grounded in the cited Finance evidence.",
        ),
      ).toBeVisible({ timeout: 2 * 60 * 1_000 });
    } else {
      await expect(page.getByRole("list", { name: "Sources" })).toBeVisible({
        timeout: 3 * 60 * 1_000,
      });
    }
    await expect(page.getByRole("list", { name: "Sources" })).toBeVisible();

    const runs = await jsonResponse<RunList>(
      await request.get(
        apiPath(`/v1/sessions/${qualificationSession.session_id}/runs`),
      ),
      "Assistant Run history",
    );
    const run = runs.items.find(
      (item) => item.request_message === qualificationMessage,
    );
    expect(run?.status).toBe("completed");
    expect(run?.result?.status).toBe("completed");
    expect(run?.result?.summary).not.toBe("");
    expect(run?.result?.agent_results[0]?.evidence.length).toBeGreaterThan(0);
    expect(run).toBeDefined();
    if (providerMode === "live") {
      expect(run?.result?.selected_agent_ids).toContain("news_synthesizer");
      const news = run?.result?.agent_results.find(
        (agent) => agent.agent_id === "news_synthesizer",
      );
      expect(news?.evidence.length).toBeGreaterThan(0);
      expect(
        news?.evidence.every(
          (item) => item.publisher.length > 0 && item.canonical_url.length > 0,
        ),
      ).toBe(true);
    }

    const eventHistory = await jsonResponse<RunEventHistory>(
      await request.get(
        apiPath(
          `/v1/sessions/${qualificationSession.session_id}/runs/${run!.execution_id}/events`,
        ),
      ),
      "persisted RunEvents",
    );
    expect(eventHistory.events.length).toBeGreaterThan(0);
    expect(eventHistory.events.map((event) => event.sequence)).toEqual(
      eventHistory.events.map((_, index) => index + 1),
    );
    expect(containsSensitiveTelemetryKey(eventHistory.events)).toBe(false);
    expect(JSON.stringify(eventHistory.events)).not.toContain(
      qualificationMessage,
    );
    if (providerMode === "live") {
      const measuredModelEvents = eventHistory.events.filter(
        (event) =>
          event.event_type === "model_completed" &&
          event.status === "completed" &&
          event.usage.availability === "measured" &&
          (event.usage.total_tokens ?? 0) > 0 &&
          event.usage.method !== null,
      );
      expect(measuredModelEvents.length).toBeGreaterThan(0);
    }
    const replay = await request.get(
      apiPath(
        `/v1/sessions/${qualificationSession.session_id}/runs/${run!.execution_id}/stream`,
      ),
      {
        headers: {
          Accept: "text/event-stream",
          "Last-Event-ID": eventHistory.events[0]!.event_id,
        },
      },
    );
    expect(replay.ok()).toBeTruthy();
    expect(replay.headers()["content-type"]).toContain("text/event-stream");
    const replayText = await replay.text();
    expect(replayText).toContain("event: run_event");
    expect(replayText).not.toContain(
      `id: ${eventHistory.events[0]!.event_id}\n`,
    );

    await page.getByRole("button", { name: "Portfolio", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Portfolio dashboard" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Import portfolio" }).click();
    const importDialog = page.getByRole("dialog", { name: "Import positions" });
    await importDialog
      .getByRole("button", { name: "JSON / CSV / XLSX" })
      .click();
    await importDialog
      .getByLabel("Choose a portfolio file")
      .setInputFiles(portfolioFixture);
    const portfolioLabel = `Synthetic ${revision.slice(0, 8)}`;
    await importDialog.getByLabel("Portfolio label").fill(portfolioLabel);
    await importDialog.getByRole("button", { name: "Validate import" }).click();
    await expect(
      importDialog
        .getByRole("status")
        .filter({ hasText: "Ready for approval" }),
    ).toBeVisible();
    await importDialog
      .getByRole("button", { name: "Save validated portfolio" })
      .click();
    await expect(
      page.getByRole("status").filter({ hasText: "Portfolio saved" }),
    ).toBeVisible();

    const portfolios = await jsonResponse<ImportedPortfolio[]>(
      await request.get(
        apiPath(`/v1/sessions/${qualificationSession.session_id}/portfolios`),
      ),
      "saved Portfolios",
    );
    const portfolio = portfolios.find((item) => item.label === portfolioLabel);
    expect(portfolio).toBeDefined();
    const portfolioCard = page
      .locator(".portfolio-library article")
      .filter({ hasText: portfolioLabel });
    await portfolioCard.getByRole("button", { name: "Analyze" }).click();
    await expect(
      page.getByRole("heading", { name: "Allocation and coverage" }),
    ).toBeVisible();
    const snapshots = await jsonResponse<PortfolioSnapshot[]>(
      await request.get(
        apiPath(
          `/v1/sessions/${qualificationSession.session_id}/portfolios/${portfolio!.portfolio_id}/snapshots`,
        ),
      ),
      "Portfolio Snapshots",
    );
    expect(snapshots.length).toBeGreaterThan(0);
    expect(snapshots[0]?.snapshot_id).toMatch(/^snapshot-/);
    await expectNoSeriousAxeViolations(page);

    await page.getByRole("button", { name: "Market" }).click();
    const marketQuery = page.getByRole("region", {
      name: "Price history",
      exact: true,
    });
    if (providerMode === "live") {
      await marketQuery
        .getByRole("textbox", { name: "Symbol", exact: true })
        .fill("IBM");
    }
    if (appPlatformCandidate) {
      expect(marketHistoryStartDate).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      expect(marketHistoryEndDate).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      expect(marketHistoryStartDate <= marketHistoryEndDate).toBeTruthy();
      await marketQuery
        .getByRole("textbox", { name: "From", exact: true })
        .fill(marketHistoryStartDate);
      await marketQuery
        .getByRole("textbox", { name: "To", exact: true })
        .fill(marketHistoryEndDate);
    }
    const historyResponse = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        response.url().includes("/market/history"),
    );
    await marketQuery
      .getByRole("button", { name: "View market data", exact: true })
      .click();
    const marketHistoryResponse = await historyResponse;
    expect(marketHistoryResponse.ok(), "market history response").toBeTruthy();
    const observedHistory =
      (await marketHistoryResponse.json()) as HistoricalResult;
    if (providerMode === "credential_free") {
      await expect(page.getByText("Synthetic demo data").first()).toBeVisible();
      expect(observedHistory.provenance.is_synthetic).toBe(true);
    } else {
      expect(observedHistory.status).toBe("success");
      expect(observedHistory.series?.bars.length).toBeGreaterThan(0);
      expect(observedHistory.provenance).toMatchObject({
        provider: marketProvider,
        mode: "live",
        is_synthetic: false,
      });
      await expect(page.getByText("Synthetic demo data")).toHaveCount(0);
    }
    const historyTable = page.getByRole("table", {
      name: "Daily provider observations",
    });
    await expect(historyTable).toBeVisible();
    if (providerMode === "credential_free" && appPlatformCandidate) {
      await expect(historyTable.getByRole("row")).toHaveCount(3);
    }
    await expectNoSeriousAxeViolations(page);

    await page.getByRole("button", { name: "Goals" }).click();
    await page.getByRole("button", { name: "Compare scenarios" }).click();
    await expect(
      page.getByRole("heading", { name: "Scenario comparison" }),
    ).toBeVisible();
    await expect(
      page.getByRole("table", {
        name: "Backend-calculated scenario outcomes and assumptions",
      }),
    ).toBeVisible();
    await expectNoSeriousAxeViolations(page);

    await page.getByRole("button", { name: "Inspector" }).click();
    await expect(
      page.getByRole("heading", { name: "Measured execution graph" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Ordered event timeline" }),
    ).toBeVisible();
    await expect(page.locator(".inspector-timeline li")).toHaveCount(
      eventHistory.events.length,
    );
    await page.getByRole("button", { name: "Resume event stream" }).click();
    await expect(
      page.getByRole("button", { name: "Resume event stream" }),
    ).toBeEnabled();
    await expectNoSeriousAxeViolations(page);

    await page.getByRole("button", { name: "Assistant" }).click();
    await page.getByRole("button", { name: "Clear active session" }).click();
    await page.getByRole("button", { name: "Archive and start fresh" }).click();
    await expect
      .poll(async () => {
        const candidateSessionId = await storedSessionId(
          page,
          identity.principal_id,
        );
        return (
          candidateSessionId !== null &&
          candidateSessionId !== qualificationSession.session_id
        );
      })
      .toBe(true);
    const replacement = await storedSessionId(page, identity.principal_id);
    expect(replacement).not.toBeNull();
    createdSessions.add(replacement!);

    await page.getByRole("button", { name: "History" }).click();
    await expect(
      page.getByRole("heading", { name: "Session history" }),
    ).toBeVisible();
    const historyCard = page
      .locator(".history-list article")
      .filter({ hasText: label });
    await expect(historyCard).toBeVisible();
    await historyCard
      .getByRole("button", { name: "View conversation" })
      .click();
    await expect(page.getByText(qualificationMessage)).toBeVisible();
    await historyCard.getByRole("button", { name: "Delete" }).click();
    await historyCard
      .getByRole("button", { name: "Delete permanently" })
      .click();
    await expect(historyCard).toHaveCount(0);
    await expectNoSeriousAxeViolations(page);

    createdSessions.delete(qualificationSession.session_id);
  } finally {
    if (principalId !== null) {
      let currentSessionId = await storedSessionId(page, principalId);
      if (currentSessionId === null) {
        // Archiving deliberately clears the old key before the replacement
        // Session is stored. Give that in-flight creation a bounded cleanup
        // window even when a later qualification assertion fails.
        await page
          .waitForFunction(
            ({ key }) => window.localStorage.getItem(key) !== null,
            { key: `aifa.session.${principalId}` },
            { timeout: 10_000 },
          )
          .catch(() => undefined);
        currentSessionId = await storedSessionId(page, principalId);
      }
      if (currentSessionId !== null) createdSessions.add(currentSessionId);
    }
    const cleanupResults = await Promise.all(
      [...createdSessions].map((sessionId) =>
        cleanupSession(request, sessionId),
      ),
    );
    cleanupPassed = cleanupResults.every(Boolean);
  }

  expect(
    cleanupPassed,
    "all qualification-created Sessions were deleted",
  ).toBeTruthy();
  const legacyEvidence = {
    schema_version: "1",
    status: "qualified",
    qualification_revision: revision,
    generated_at: new Date().toISOString(),
    target: `${targetOrigin}/finance_assistant`,
    access: {
      owner: ownerEmail,
      identity_mode: identityMode,
      anonymous: "denied_by_prior_edge_evidence",
      direct_origin: "denied_by_prior_edge_evidence",
    },
    deployed_images: {
      backend: process.env.AIFA_DEPLOYED_BACKEND_IMAGE,
      frontend: process.env.AIFA_DEPLOYED_FRONTEND_IMAGE,
    },
    provider_boundary: {
      provider_mode: "credential_free",
      model_mode: "credential_free",
      live_provider_secrets_present: false,
    },
    prior_evidence: priorEvidence,
    journeys: {
      [identityMode === "app_platform"
        ? "owner_app_platform_identity"
        : "owner_iap_identity"]: "passed",
      managed_readiness_and_active_knowledge: "passed",
      assistant_run_and_sse_replay: "passed",
      portfolio_import_snapshot_and_context: "passed",
      credential_free_market_provenance: "passed",
      goal_projection: "passed",
      history_archive_and_delete: "passed",
      inspector_run_event_reconciliation: "passed",
      accessibility_critical_views:
        "passed_no_serious_or_critical_axe_findings",
      synthetic_state_cleanup: "passed",
    },
    limitations: [
      "Owner-only private-demo qualification; viewer admission is disabled.",
      "Live OpenAI, market, and news providers were not enabled or called.",
      "Backup/PITR, HA, load/soak, SLO/alert, and incident rehearsals remain deferred.",
    ],
    secret_payloads_recorded: false,
  };
  const appPlatformEvidence = {
    schema_version: "3",
    status: "qualified",
    qualification_revision: revision,
    generated_at: new Date().toISOString(),
    route_intent: "/finance_assistant",
    access: {
      identity_mode: "app_platform",
      active_owner_verified: true,
      anonymous: "denied_by_operator_readback",
      direct_origin: "denied_by_operator_readback",
    },
    deployed_images: {
      backend: process.env.AIFA_DEPLOYED_BACKEND_IMAGE,
      frontend: process.env.AIFA_DEPLOYED_FRONTEND_IMAGE,
    },
    provider_boundary: {
      provider_mode: providerMode,
      model_mode: modelMode,
      live_provider_secrets_present: providerMode === "live",
      model_provider: providerMode === "live" ? "openai" : null,
      market_provider: providerMode === "live" ? marketProvider : null,
      news_provider: providerMode === "live" ? "tavily" : null,
    },
    journeys: {
      owner_app_platform_identity: "passed",
      managed_readiness_and_active_knowledge: "passed",
      assistant_run_and_sse_replay: "passed",
      portfolio_import_snapshot_and_context: "passed",
      ...(providerMode === "credential_free"
        ? { credential_free_market_provenance: "passed" }
        : {
            live_provider_readiness: "passed",
            live_model_usage: "passed_measured",
            live_market_provenance: "passed",
            live_news_attribution: "passed",
            log_and_trace_redaction: "passed",
          }),
      goal_projection: "passed",
      history_archive_and_delete: "passed",
      inspector_run_event_reconciliation: "passed",
      accessibility_critical_views:
        "passed_no_serious_or_critical_axe_findings",
      synthetic_state_cleanup: "passed",
    },
    cleanup: "passed",
    secret_payloads_recorded: false,
    identity_values_recorded: false,
    browser_state_recorded: false,
  };
  const evidence = appPlatformCandidate ? appPlatformEvidence : legacyEvidence;
  writeFileSync(evidencePath, `${JSON.stringify(evidence, null, 2)}\n`, {
    encoding: "utf8",
    mode: 0o600,
  });
});
