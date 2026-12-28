QDRANT_URL ?= http://127.0.0.1:6333
DEPLOYMENT_ENVIRONMENT ?= staging
INTEGRATION_BUNDLE ?=
INTEGRATION_BUNDLE_DIGEST ?=
QUALIFICATION_KIND ?= candidate
TARGET_ENVIRONMENT ?= staging
DEPLOYMENT_ID ?=
APPS_PLATFORM_REPOSITORY ?=

# Explicit FA_DEBUG values override the ignored files. Read the first file containing the key
# in preference order, with the legacy project environment file last. Treat values as data.
FA_DEBUG_FILE_VALUE := $(strip $(shell awk \
	'/^[[:space:]]*FA_DEBUG[[:space:]]*=/ { \
		if (source != "" && source != FILENAME) exit; \
		source = FILENAME; \
		sub(/^[^=]*=/, ""); \
		print; \
	}' $(wildcard .env/.operator.env .env/.gcp.env) </dev/null 2>/dev/null))
FA_DEBUG ?= $(FA_DEBUG_FILE_VALUE)
FA_DEBUG_OPERATOR_TARGETS := gcp-project-bootstrap-check gcp-project-bootstrap \
	gcp-project-check platform-connect-check enable-platform-connect \
	app-platform-layer-plan app-platform-layer-apply \
	app-platform-layer-output app-platform-layer-deploy app-platform-database-privileges \
	app-platform-migrate app-platform-live-provider-capability-activate \
	app-platform-attachment-resolution app-platform-images-publish \
	app-platform-image-retention-review \
	app-platform-image-retention-guard app-platform-image-retention-cleanup \
	app-platform-image-retention-recover app-platform-image-retention-protection-publish \
	app-platform-image-retention-protection-invalidate app-platform-image-retention-protection-refresh \
	app-platform-attachments-readback deploy-prepare-finance \
	app-platform-deployment-status app-platform-registration-verify app-platform-candidate-qualify \
	app-platform-release-qualify bootstrap-owner \
	app-platform-candidate-preflight app-platform-deployment-intent app-platform-candidate
$(FA_DEBUG_OPERATOR_TARGETS): export FA_DEBUG := $(FA_DEBUG)

.PHONY: backend-sync backend-dev backend-check infrastructure-python-sync \
	infrastructure-python-check frontend-install frontend-dev frontend-check \
	qdrant-up qdrant-status qdrant-stop qdrant-check knowledge-finance knowledge-tax \
	knowledge-validate knowledge-check calculations-check providers-check assistant-check \
	model-check api-check product-ui-check inspector-check qualification-check release-check \
	verify m1-check m2-check m3-check m4-check m4-1-check \
	m5-check m6-check m7-check provider-live-check model-live-check observability-up observability-status \
	observability-stop response-cache-up response-cache-status response-cache-stop \
	response-cache-check response-cache-calibrate response-cache-benchmark m6-1-check m8-check \
	mcp-stdio m9-check managed-state-migrate managed-state-status managed-state-retention \
	bootstrap-owner \
	managed-state-postgres-up managed-state-postgres-status managed-state-postgres-stop \
	managed-state-postgres-check delivery-check infrastructure-format-check \
	historical-infrastructure-check app-platform-infrastructure-check infrastructure-check \
	container-build \
	app-platform-contracts-check app-platform-foundation-check \
	app-platform-source-check \
	source-images-create app-platform-images-publish \
	app-platform-image-retention-review \
	app-platform-image-retention-guard app-platform-image-retention-cleanup \
	app-platform-image-retention-recover app-platform-image-retention-protection-publish \
	app-platform-image-retention-protection-invalidate app-platform-image-retention-protection-refresh \
	app-platform-image-retention-check \
	app-platform-layer-input app-platform-layer-plan app-platform-layer-apply \
	app-platform-layer-output \
	app-platform-attachments-check app-platform-attachment-input-check \
	app-platform-attachment-input-create \
	app-platform-live-provider-capability-activate \
	app-platform-handoff-create \
	app-platform-deployment-status app-platform-registration-verify app-platform-candidate-qualify \
	app-platform-release-qualify \
	deploy-prepare-finance \
	app-platform-candidate-preflight app-platform-candidate \
	mirror-merged-main-images set-deployment-image-variables knowledge-release-staging \
	rotate-qdrant-runtime-key-staging private-edge-up private-edge-down qualify-private-demo \
	live-providers-staging-up live-providers-staging-down


## Backend development and management tasks.

## Install or synchronize pinned backend dependencies with uv.
backend-sync:
	cd backend && uv sync

## Run the loopback FastAPI development server with automatic reload.
backend-dev:
	cd backend && uv run uvicorn ai_finance_assistant.api.app:app --reload --host 127.0.0.1 --port 8000

## Run backend formatting, lint, type, test, and coverage gates.
backend-check:
	cd backend && uv run ruff format --check .
	cd backend && uv run ruff check .
	cd backend && uv run mypy
	cd backend && uv run pytest --cov=ai_finance_assistant --cov-report=term-missing

## Install or synchronize pinned Finance infrastructure Python dependencies with uv.
infrastructure-python-sync:
	cd infrastructure/python && uv sync

## Run independent infrastructure Python formatting, lint, typing, and deterministic tests.
infrastructure-python-check:
	cd infrastructure/python && uv run ruff format --check .
	cd infrastructure/python && uv run ruff check .
	cd infrastructure/python && uv run mypy
	cd infrastructure/python && uv run pytest -q



## Frontend development and management tasks.

## Install pinned frontend dependencies with pnpm.
frontend-install:
	cd frontend && pnpm install

## Run the Vite development server at the /finance_assistant base path.
frontend-dev:
	cd frontend && pnpm dev

## Run frontend formatting, lint, type, unit-test, and production-build gates.
frontend-check:
	cd frontend && pnpm format:check
	cd frontend && pnpm lint
	cd frontend && pnpm typecheck
	cd frontend && pnpm test
	cd frontend && pnpm build



## Qdrant development and management tasks.

## Start the persistent loopback Qdrant development service.
qdrant-up:
	docker compose up -d qdrant

## Show the loopback Qdrant development service status.
qdrant-status:
	docker compose ps qdrant

## Stop loopback Qdrant without deleting its persistent volume.
qdrant-stop:
	docker compose stop qdrant

## Run the explicit integration suite against the configured Qdrant URL.
qdrant-check:
	cd backend && AIFA_TEST_QDRANT_URL=$(QDRANT_URL) uv run pytest -q tests/test_qdrant_integration.py

## Build, evaluate, and activate the versioned Finance knowledge collection.
knowledge-finance:
	cd backend && uv run python -m ai_finance_assistant.knowledge.cli --qdrant-url $(QDRANT_URL) run --kb finance_education --qrels data/knowledge/finance-education/retrieval-cases.v1.json --activate

## Build, evaluate, and activate the versioned Tax knowledge collection.
knowledge-tax:
	cd backend && uv run python -m ai_finance_assistant.knowledge.cli --qdrant-url $(QDRANT_URL) run --kb tax_education --qrels data/knowledge/tax-education/retrieval-cases.v1.json --activate

## Validate both active Finance and Tax knowledge collection contracts.
knowledge-validate:
	cd backend && uv run python -m ai_finance_assistant.knowledge.cli --qdrant-url $(QDRANT_URL) validate --kb finance_education
	cd backend && uv run python -m ai_finance_assistant.knowledge.cli --qdrant-url $(QDRANT_URL) validate --kb tax_education



## Redis response-cache development and management tasks.

## Start the loopback Redis response-cache service.
response-cache-up:
	docker compose up -d redis-response-cache

## Show the loopback Redis response-cache service status.
response-cache-status:
	docker compose ps redis-response-cache

## Stop the loopback Redis response-cache service.
response-cache-stop:
	docker compose stop redis-response-cache

## Run Redis response-cache integration tests against the loopback service.
response-cache-check:
	cd backend && AIFA_TEST_REDIS_URL=redis://127.0.0.1:6379/0 uv run pytest -q -m redis tests/test_response_cache_redis.py

## Evaluate the pinned semantic response-cache similarity threshold.
response-cache-calibrate:
	cd backend && uv run python -m ai_finance_assistant.response_cache.evaluation --cases data/response-cache/semantic-calibration.v1.json --minimum-similarity 0.92

## Benchmark deterministic response-cache outcomes and avoided model work.
response-cache-benchmark:
	cd backend && AIFA_ENV_FILE=.test.env uv run python -m ai_finance_assistant.response_cache.benchmark --samples 20 --model-delay-ms 10



## Observability development and management tasks.

## Start the optional loopback OpenTelemetry Collector debug sink.
observability-up:
	docker compose --profile observability up -d otel-collector

## Show the loopback OpenTelemetry Collector status.
observability-status:
	docker compose --profile observability ps otel-collector

## Stop the loopback OpenTelemetry Collector.
observability-stop:
	docker compose --profile observability stop otel-collector



## Finance Assistant MCP server management tasks.

## Start the read-only Finance Assistant MCP server over stdio.
mcp-stdio:
	cd backend && uv run python -m ai_finance_assistant.mcp_adapter



## Managed-state development and management tasks.


## Apply the configured application and checkpoint database migrations.
managed-state-migrate:
	cd backend && uv run python -m ai_finance_assistant.persistence.cli migrate

## Report configured managed-state schema compatibility without exposing secrets.
managed-state-status:
	cd backend && uv run python -m ai_finance_assistant.persistence.cli status

## Apply the configured Session, RunEvent, Portfolio, and cache retention policy.
managed-state-retention:
	cd backend && uv run python -m ai_finance_assistant.persistence.cli retention

## Start the disposable loopback PostgreSQL qualification fixture.
managed-state-postgres-up:
	docker compose --profile managed-state up -d postgres-managed-state

## Show the disposable PostgreSQL qualification fixture status.
managed-state-postgres-status:
	docker compose --profile managed-state ps postgres-managed-state

## Stop the disposable PostgreSQL qualification fixture.
managed-state-postgres-stop:
	docker compose --profile managed-state stop postgres-managed-state

## Run managed-persistence integration tests against the loopback PostgreSQL fixture.
managed-state-postgres-check:
	cd backend && AIFA_TEST_POSTGRES_DSN=postgresql://aifa_qualification@127.0.0.1:55432/aifa_qualification uv run pytest -q -m postgres tests/test_managed_persistence.py

## Verify formatting shared by the historical and current Terraform scopes.
infrastructure-format-check:
	terraform fmt -check -recursive infrastructure/terraform

## Validate the historical M11 Terraform roots and their retained regression contracts.
historical-infrastructure-check: infrastructure-format-check
	cd infrastructure/terraform/bootstrap && terraform init -backend=false && terraform validate
	cd infrastructure/terraform/shared && terraform init -backend=false && terraform validate
	cd infrastructure/terraform/environments/staging && terraform init -backend=false && terraform validate
	cd infrastructure/terraform/environments/staging-workloads && terraform init -backend=false && terraform validate
	cd infrastructure/terraform/environments/staging-edge && terraform init -backend=false && terraform validate
	cd backend && uv run pytest -q tests/test_staging_infrastructure.py tests/test_private_edge.py tests/test_live_provider_deployment.py

## Validate only the M12 App Platform Finance roots, plans, and contracts.
app-platform-infrastructure-check: infrastructure-format-check infrastructure-python-check
	cd infrastructure/terraform/app-platform-bootstrap && terraform init -backend=false && terraform validate
	cd infrastructure/terraform/environments/app-platform-staging-delivery && terraform init -backend=false && terraform validate
	cd infrastructure/terraform/environments/app-platform-staging-foundation && terraform init -backend=false && terraform validate
	cd infrastructure/terraform/environments/app-platform-staging-attachments && terraform init -backend=false && terraform validate
	cd infrastructure/terraform/qualification/app-platform-foundation-plan && terraform init -backend=false && terraform validate
	cd infrastructure/terraform/qualification/app-platform-attachments-plan && terraform init -backend=false && terraform validate
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.foundation_plan
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.attachment_plan
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.attachment_plan --input ../../backend/data/qualification/deployment/app-platform/attachment-plan-input.staging.live.synthetic.v1.json
	cd backend && uv run pytest -q tests/test_app_platform_handoff.py tests/test_delivery_workflows.py tests/test_runtime_config.py tests/test_platform_identity.py

## Run both the historical M11 and current M12 infrastructure regression gates.
infrastructure-check: historical-infrastructure-check app-platform-infrastructure-check

## Build the local non-root backend and frontend container images.
container-build:
	docker build --file infrastructure/container/backend/Dockerfile --tag ai-finance-assistant-backend:local .
	docker build --file infrastructure/container/frontend/Dockerfile --tag ai-finance-assistant-frontend:local .

## Mirror both merged-main GHCR images into Artifact Registry by immutable digest.
mirror-merged-main-images:
	./infrastructure/terraform/scripts/mirror-merged-main-images.sh

## Set and verify backend/frontend image variables for DEPLOYMENT_ENVIRONMENT.
set-deployment-image-variables:
	./infrastructure/terraform/scripts/set-deployment-image-variables.sh "$(DEPLOYMENT_ENVIRONMENT)"

## Transfer and qualify shared knowledge collections in staging.
knowledge-release-staging:
	./infrastructure/terraform/scripts/release-shared-knowledge.sh

## Qualify and rotate the staging Qdrant read-only runtime key.
rotate-qdrant-runtime-key-staging:
	./infrastructure/terraform/scripts/rotate-qdrant-runtime-key.sh



## Operator runsProject and App Platform development and management tasks.
.PHONY: app-platform-candidate-runs-preflight app-platform-deployment-intent \
	app-platform-bundle-import app-platform-source-images-create \
	app-platform-layer-deploy app-platform-image-publish \
	finance-knowledge-release app-platform-database-privileges \
	app-platform-migrate app-platform-live-provider-capability-activate \
	app-platform-attachment-resolution \
	app-platform-attachments-readback

### Finance deployment & platform handoff runs preflight
app-platform-candidate-runs-preflight:
	@echo "Running Finance handoff-preparation preflight checks..."
	@echo
	@echo "Resolving and validating the deployment profile..."
	@$(MAKE) app-platform-candidate-preflight \
		QUALIFICATION_KIND="$(QUALIFICATION_KIND)" \
		$(if $(filter true,$(PREFLIGHT_RECORD_APPROVED)),PREFLIGHT_RECORD_APPROVED=true,)
	@echo
	@echo "Running verification..."
	@$(MAKE) verify PREFLIGHT_RECORD_APPROVED=
	@echo
	@echo "Running GCP project check..."
	@$(MAKE) gcp-project-check PREFLIGHT_RECORD_APPROVED=

## Create one approved immutable staging Candidate, Release, or dirty-test deployment intent.
app-platform-deployment-intent:
	@cd infrastructure/python && uv run python -m finance_assistant_infrastructure.deployment_cli \
		intent-create \
		--qualification-kind "$(QUALIFICATION_KIND)" \
		--target-environment "$(TARGET_ENVIRONMENT)" $(if $(strip $(DEPLOYMENT_INTENT_RESULT_FILE)),--result-file "$(abspath $(DEPLOYMENT_INTENT_RESULT_FILE))",)

## Import one application-validated Platform bundle projection into an immutable transaction.
app-platform-bundle-import:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	@test -n "$(INTEGRATION_BUNDLE)" || (echo "INTEGRATION_BUNDLE is required" >&2; exit 2)
	@test -n "$(INTEGRATION_BUNDLE_DIGEST)" || (echo "INTEGRATION_BUNDLE_DIGEST is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	./infrastructure/terraform/scripts/import-app-platform-bundle.sh "$(DEPLOYMENT_ID)" "$(INTEGRATION_BUNDLE)" "$(INTEGRATION_BUNDLE_DIGEST)"

## Build or reuse source images whose branch and revision exactly match one Deployment Intent.
app-platform-source-images-create:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.source_images --deployment-id "$(DEPLOYMENT_ID)"

## Reconcile input, plan, apply, and output for one exact Finance Terraform layer.
app-platform-layer-deploy:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	@test -n "$(TERRAFORM_LAYER)" || (echo "TERRAFORM_LAYER is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.layer_deployment --deployment-id "$(DEPLOYMENT_ID)" --layer "$(TERRAFORM_LAYER)"

## Compatibility alias for the former singular image-publication task name.
app-platform-image-publish: app-platform-images-publish

## Reuse or publish transaction-bound Finance/Tax knowledge without terminal secret entry.
finance-knowledge-release:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	./infrastructure/terraform/scripts/finance-knowledge-release.sh --deployment-id "$(DEPLOYMENT_ID)"

## Install and verify base grants, then remove temporary database elevation and Data API access.
app-platform-database-privileges:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	./infrastructure/terraform/scripts/app-platform-database-privileges.sh --deployment-id "$(DEPLOYMENT_ID)" --operation base

## Reuse a freshly verified schema or execute the exact migration after privilege cleanup evidence.
app-platform-migrate:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.migration_operator --deployment-id "$(DEPLOYMENT_ID)"

## Verify and record the durable live-provider capability without reading provider payloads.
app-platform-live-provider-capability-activate:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.capability_activation --deployment-id "$(DEPLOYMENT_ID)"

## Resolve exact foundation, knowledge, image, and migration values for attachments.
app-platform-attachment-resolution:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.resolution_cli --deployment-id "$(DEPLOYMENT_ID)"

## Read and validate both deployed Cloud Run targets without changing provider or Platform state.
app-platform-attachments-readback:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.attachment_cli readback --deployment-id "$(DEPLOYMENT_ID)"



## Project and App Platform development and management tasks.
.PHONY: gcp-project-bootstrap-check gcp-project-bootstrap gcp-project-check \
	platform-connect-check enable-platform-connect \

## Verify readiness for GCP project bootstrap without mutating cloud resources.
gcp-project-bootstrap-check:
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.gcp_project_cli bootstrap-check

## Create or repair only the operator-selected Finance GCP project boundary.
gcp-project-bootstrap:
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.gcp_project_cli bootstrap

## Read back and verify the exact operator-selected Finance GCP project.
gcp-project-check:
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.gcp_project_cli check

## Verify Finance-owned APIs and Cloud Run service-agent posture required by App Platform.
platform-connect-check: gcp-project-check

## Inspect and explicitly repair Finance-owned prerequisites for platform-connect-project.
enable-platform-connect:
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.gcp_project_cli enable-platform-connect

## Verify exact active registration and create or reuse its Finance activation record.
app-platform-registration-verify:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	@test -n "$(APPS_PLATFORM_REPOSITORY)" || (echo "APPS_PLATFORM_REPOSITORY is required" >&2; exit 2)
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.application_activation \
		--deployment-id "$(DEPLOYMENT_ID)" \
		--apps-platform-repository "$(abspath $(APPS_PLATFORM_REPOSITORY))"

## Find the Finance staging deployment serving both Cloud Run services.
app-platform-deployment-status:
	@cd infrastructure/python && uv run python -m finance_assistant_infrastructure.deployment_status

## Qualify a Candidate or run a non-persisted dirty diagnostic for its immutable runtime profile.
app-platform-candidate-qualify:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	@test -n "$(APPS_PLATFORM_REPOSITORY)" || (echo "APPS_PLATFORM_REPOSITORY is required" >&2; exit 2)
	@test -d "$(APPS_PLATFORM_REPOSITORY)" || (echo "APPS_PLATFORM_REPOSITORY must identify a directory" >&2; exit 2)
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.candidate_qualification \
		--deployment-id "$(DEPLOYMENT_ID)" \
		--apps-platform-repository "$(abspath $(APPS_PLATFORM_REPOSITORY))"

## Qualify one exact accepted-main owner-only live staging Release without Platform mutation.
app-platform-release-qualify:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	@test -n "$(APPS_PLATFORM_REPOSITORY)" || (echo "APPS_PLATFORM_REPOSITORY is required" >&2; exit 2)
	@test -d "$(APPS_PLATFORM_REPOSITORY)" || (echo "APPS_PLATFORM_REPOSITORY must identify a directory" >&2; exit 2)
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.release_qualification \
		--deployment-id "$(DEPLOYMENT_ID)" \
		--apps-platform-repository "$(abspath $(APPS_PLATFORM_REPOSITORY))"

## Bootstrap the browser-authenticated initial App Platform owner exactly once.
bootstrap-owner:
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.owner_bootstrap_operator

## Verify delivery workflows, release-bundle contracts, and pinned build policy.
delivery-check:
	cd backend && uv run pytest -q tests/test_delivery_workflows.py tests/test_release_bundle.py tests/test_app_platform_handoff.py

## Verify credential-free App Platform handoff and infrastructure destruction guards.
app-platform-contracts-check:
	cd backend && uv run pytest -q tests/test_app_platform_handoff.py
	cd infrastructure/python && uv run pytest -q tests/test_detachment.py

## Compile and policy-review the credential-free Finance-owned App Platform foundation plan.
app-platform-foundation-check:
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.foundation_plan

## Verify current qualifying or dirty-test source against one immutable deployment intent.
app-platform-source-check:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.source_check --deployment-id "$(DEPLOYMENT_ID)"


## Build, scan, attest, and publish the current clean pushed source images through GitHub Actions.
source-images-create:
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.source_images

## Create or reuse one exact record-derived input for bootstrap, delivery, foundation, or attachments.
app-platform-layer-input:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	@test -n "$(TERRAFORM_LAYER)" || (echo "TERRAFORM_LAYER is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.layer_inputs_cli --deployment-id "$(DEPLOYMENT_ID)" --layer "$(TERRAFORM_LAYER)"

## Create or reuse one exact policy-reviewed saved Terraform layer plan.
app-platform-layer-plan:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	@test -n "$(TERRAFORM_LAYER)" || (echo "TERRAFORM_LAYER is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.terraform_operator plan --deployment-id "$(DEPLOYMENT_ID)" --layer "$(TERRAFORM_LAYER)"

## Apply once or reuse evidence for one previously validated exact saved Terraform layer plan.
app-platform-layer-apply:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	@test -n "$(TERRAFORM_LAYER)" || (echo "TERRAFORM_LAYER is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.terraform_operator apply --deployment-id "$(DEPLOYMENT_ID)" --layer "$(TERRAFORM_LAYER)"

## Read and bind once, or reuse, one applied Terraform layer's explicit non-secret outputs.
app-platform-layer-output:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	@test -n "$(TERRAFORM_LAYER)" || (echo "TERRAFORM_LAYER is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.terraform_operator output --deployment-id "$(DEPLOYMENT_ID)" --layer "$(TERRAFORM_LAYER)"

## Verify provenance and publish exact intent-bound images into the Finance registry by digest.
app-platform-images-publish:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.image_publication --deployment-id "$(DEPLOYMENT_ID)"

## Preview staging image retention with an optional per-package MAX_REMOVALS override.
app-platform-image-retention-review:
	@cd infrastructure/python && uv run python -m finance_assistant_infrastructure.image_retention_operator $(if $(DEPLOYMENT_ID),--deployment-id "$(DEPLOYMENT_ID)")

## Check for an outstanding staging cleanup reservation before deployment.
app-platform-image-retention-guard:
	@cd infrastructure/python && uv run python -m finance_assistant_infrastructure.image_retention_cleanup guard $(if $(DEPLOYMENT_ID),--deployment-id "$(DEPLOYMENT_ID)")

## Review and approve staging digest removals with an optional per-package MAX_REMOVALS override.
app-platform-image-retention-cleanup:
	@cd infrastructure/python && uv run python -m finance_assistant_infrastructure.image_retention_cleanup cleanup $(if $(DEPLOYMENT_ID),--deployment-id "$(DEPLOYMENT_ID)")

## Recover an interrupted staging cleanup or shared protection update.
app-platform-image-retention-recover:
	@cd infrastructure/python && uv run python -m finance_assistant_infrastructure.image_retention_cleanup recover $(if $(DEPLOYMENT_ID),--deployment-id "$(DEPLOYMENT_ID)")

## Review and publish a shared staging protection generation.
app-platform-image-retention-protection-publish:
	@cd infrastructure/python && uv run python -m finance_assistant_infrastructure.image_retention_cleanup protect $(if $(DEPLOYMENT_ID),--deployment-id "$(DEPLOYMENT_ID)")

## Invalidate shared staging protection before making an external lifecycle change.
app-platform-image-retention-protection-invalidate:
	@cd infrastructure/python && uv run python -m finance_assistant_infrastructure.image_retention_cleanup invalidate $(if $(DEPLOYMENT_ID),--deployment-id "$(DEPLOYMENT_ID)")

## Carry shared staging protection forward for a verified image publication.
app-platform-image-retention-protection-refresh:
	@cd infrastructure/python && uv run python -m finance_assistant_infrastructure.image_retention_cleanup refresh $(if $(DEPLOYMENT_ID),--deployment-id "$(DEPLOYMENT_ID)")

## Check the retention planner, provider readbacks, approval evidence, and operator ordering.
app-platform-image-retention-check:
	cd infrastructure/python && uv run pytest -q tests/test_image_retention.py


## Qualify the complete two-service attachment plan, readback, handoff, and runtime policy.
app-platform-attachments-check:
	cd infrastructure/terraform/environments/app-platform-staging-attachments && terraform init -backend=false && terraform validate
	cd infrastructure/terraform/qualification/app-platform-attachments-plan && terraform init -backend=false && terraform validate
	cd infrastructure/python && uv run pytest -q tests/test_attachments.py tests/test_operator_records.py tests/test_package_boundary.py
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.attachment_plan
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.attachment_plan --input ../../backend/data/qualification/deployment/app-platform/attachment-plan-input.staging.live.synthetic.v1.json
	cd backend && uv run pytest -q tests/test_app_platform_handoff.py tests/test_runtime_config.py tests/test_platform_identity.py

## Validate one exact immutable deployment transaction after read-only project validation.
app-platform-attachment-input-check:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.attachment_cli check --deployment-id "$(DEPLOYMENT_ID)"

## Create the private complete-set attachment variables for one immutable transaction.
app-platform-attachment-input-create:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) platform-connect-check
	cd infrastructure/python && uv run python -m finance_assistant_infrastructure.attachment_cli input-create --deployment-id "$(DEPLOYMENT_ID)"

## Reconcile all Finance-owned assets and exact readbacks required before Platform handoff.
deploy-prepare-finance:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-image-retention-guard DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) app-platform-layer-deploy DEPLOYMENT_ID="$(DEPLOYMENT_ID)" TERRAFORM_LAYER="bootstrap"
	$(MAKE) app-platform-layer-deploy DEPLOYMENT_ID="$(DEPLOYMENT_ID)" TERRAFORM_LAYER="delivery"
	$(MAKE) app-platform-images-publish DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) app-platform-image-retention-protection-refresh DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) app-platform-image-retention-cleanup DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) app-platform-layer-deploy DEPLOYMENT_ID="$(DEPLOYMENT_ID)" TERRAFORM_LAYER="foundation"
	$(MAKE) finance-knowledge-release DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) app-platform-database-privileges DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) app-platform-migrate DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) app-platform-live-provider-capability-activate DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) app-platform-attachment-resolution DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	$(MAKE) app-platform-layer-deploy DEPLOYMENT_ID="$(DEPLOYMENT_ID)" TERRAFORM_LAYER="attachments"
	$(MAKE) app-platform-attachments-readback DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	@echo "Finance deployment $(DEPLOYMENT_ID) is ready for Application Handoff Request creation."

## Create or verify an immutable Application Handoff Request with optional CATALOGUE_VISIBILITY.
app-platform-handoff-create:
	@test -n "$(DEPLOYMENT_ID)" || (echo "DEPLOYMENT_ID is required" >&2; exit 2)
	$(MAKE) app-platform-source-check DEPLOYMENT_ID="$(DEPLOYMENT_ID)"
	./infrastructure/terraform/scripts/create-app-platform-handoff.sh "$(DEPLOYMENT_ID)"

## Verify exact source, CLI authentication, Finance project, and current Terraform contracts.
app-platform-candidate-preflight:
	@cd infrastructure/python && uv run python -m finance_assistant_infrastructure.candidate_preflight \
		--qualification-kind "$(QUALIFICATION_KIND)" \
		$(if $(filter true,$(PREFLIGHT_RECORD_APPROVED)),--result-write-approved,)
	$(MAKE) app-platform-infrastructure-check
	@echo "Finance $(QUALIFICATION_KIND) handoff-preparation preflight passed."

## Prepare one Finance-owned deployment and stop at the App Platform handoff boundary.
app-platform-candidate:
	@test -n "$(INTEGRATION_BUNDLE)" || (echo "INTEGRATION_BUNDLE is required" >&2; exit 2)
	@test -f "$(INTEGRATION_BUNDLE)" || (echo "INTEGRATION_BUNDLE must identify a regular file" >&2; exit 2)
	@test -n "$(INTEGRATION_BUNDLE_DIGEST)" || (echo "INTEGRATION_BUNDLE_DIGEST is required" >&2; exit 2)
	./infrastructure/terraform/scripts/app-platform-candidate.sh \
		"$(QUALIFICATION_KIND)" \
		"$(TARGET_ENVIRONMENT)" \
		"$(abspath $(INTEGRATION_BUNDLE))" \
		"$(INTEGRATION_BUNDLE_DIGEST)"



## Deterministic checks for backend, frontend, Qdrant, and knowledge collections.

## Run complete backend, frontend, and infrastructure Python deterministic checks.
verify: backend-check frontend-check infrastructure-python-check

## Run application checks plus Qdrant integration and active-collection validation.
knowledge-check: verify qdrant-check knowledge-validate

## Run deterministic Portfolio, Goal, and cash-flow contract tests.
calculations-check:
	cd backend && uv run pytest -q tests/test_portfolio_import.py tests/test_portfolio_analysis.py tests/test_goal_projection.py tests/test_cash_flow_contracts.py

## Run deterministic market/news provider formatting, typing, and adapter tests.
providers-check:
	cd backend && uv run ruff format --check src tests
	cd backend && uv run ruff check src tests
	cd backend && uv run mypy
	cd backend && uv run pytest -q tests/test_provider_adapters.py

## Run six-agent routing, workflow, application, and observability checks.
assistant-check:
	cd backend && uv run ruff format --check src tests
	cd backend && uv run ruff check src tests
	cd backend && uv run mypy
	cd backend && uv run pytest -q tests/test_routing.py tests/test_agents.py tests/test_workflow.py tests/test_workflow_application.py tests/test_observability.py

## Run credential-free OpenAI adapter, model factory, workflow, and observability checks.
model-check:
	cd backend && uv run ruff format --check src tests
	cd backend && uv run ruff check src tests
	cd backend && uv run mypy
	cd backend && uv run pytest -q tests/test_openai_model_adapter.py tests/test_model_factory.py tests/test_agents.py tests/test_workflow.py tests/test_workflow_application.py tests/test_observability.py

## Run REST/SSE, persistence, provider-cache, health, and API observability checks.
api-check:
	cd backend && uv run ruff format --check src tests
	cd backend && uv run ruff check src tests
	cd backend && uv run mypy
	cd backend && uv run pytest -q tests/test_http_api.py tests/test_persistence.py tests/test_durable_provider_cache.py tests/test_api_observability.py tests/test_public_http_contract.py tests/test_health.py

## Run frontend gates plus browser-contract, API, telemetry, and Playwright journeys.
product-ui-check: frontend-check
	cd backend && uv run ruff format --check src tests
	cd backend && uv run ruff check src tests
	cd backend && uv run mypy
	cd backend && uv run pytest -q tests/test_browser_telemetry.py tests/test_frontend_contract.py tests/test_http_api.py tests/test_public_http_contract.py
	cd frontend && pnpm test:e2e

## Run frontend gates plus Inspector fidelity, redaction, API, and Playwright checks.
inspector-check: frontend-check
	cd backend && uv run ruff format --check src tests
	cd backend && uv run ruff check src tests
	cd backend && uv run mypy
	cd backend && uv run pytest -q tests/test_inspector_contract.py tests/test_http_api.py tests/test_persistence.py tests/test_api_observability.py tests/test_contracts.py tests/test_redaction.py
	cd frontend && pnpm exec playwright test e2e/execution-inspector.spec.ts

## Regenerate the full EVAL-01–EVAL-18 qualification report.
qualification-check:
	cd backend && .venv/bin/python -m ai_finance_assistant.evaluation.runner --manifest data/qualification/release-cases.v1.json --repo-root .. --output artifacts/release/qualification-report.v1.json --profile full

## Run coverage, full qualification, MCP/release audits, and Compose validation.
release-check:
	cd frontend && pnpm test:coverage
	$(MAKE) qualification-check
	cd backend && AIFA_REQUIRE_QUALIFICATION_PASS=true uv run pytest -q tests/test_mcp_adapter.py tests/test_release_bundle.py
	docker compose config --quiet

## Run explicitly authorized quota-bounded live market/news provider tests.
provider-live-check:
	cd backend && AIFA_TEST_ENV_FILE=.env AIFA_RUN_LIVE_PROVIDER_TESTS=true AIFA_PROVIDER_MODE=live uv run pytest -q -m live_provider tests/test_live_provider_adapters.py

## Run explicitly authorized quota-bounded live OpenAI model tests.
model-live-check:
	cd backend && AIFA_TEST_ENV_FILE=.env AIFA_RUN_LIVE_MODEL_TESTS=true AIFA_MODEL_MODE=openai_live uv run pytest -q -m live_model tests/test_live_model_adapter.py



## Staging private edge management and qualification tasks.


## Create and qualify the staging HTTPS, IAP, routing, and DNS edge.
private-edge-up:
	./infrastructure/terraform/scripts/private-edge-up.sh

## Remove the staging private edge after its reviewed DNS and audience shutdown.
private-edge-down:
	./infrastructure/terraform/scripts/private-edge-down.sh

## Run the owner-authenticated deployed credential-free product qualification.
qualify-private-demo:
	./infrastructure/terraform/scripts/qualify-private-demo.sh

## Activate and qualify the approved owner-only staging live-provider posture.
live-providers-staging-up:
	./infrastructure/terraform/scripts/live-providers-staging-up.sh

## Restore credential-free staging and remove disposable provider secrets.
live-providers-staging-down:
	./infrastructure/terraform/scripts/live-providers-staging-down.sh


## Compatibility aliases for various gates.

## Compatibility alias for the knowledge capability gate.
m1-check: knowledge-check
## Compatibility alias for the deterministic calculations gate.
m2-check: calculations-check
## Compatibility alias for the provider-adapter gate.
m3-check: providers-check
## Compatibility alias for the six-agent workflow gate.
m4-check: assistant-check
## Compatibility alias for the live-model adapter gate.
m4-1-check: model-check
## Compatibility alias for the REST, SSE, and persistence gate.
m5-check: api-check
## Compatibility alias for the product UI gate.
m6-check: product-ui-check
## Run response-cache formatting, typing, API, workflow, evaluation, and benchmark tests.
m6-1-check:
	cd backend && uv run ruff format --check src tests
	cd backend && uv run ruff check src tests
	cd backend && uv run mypy
	cd backend && uv run pytest -q tests/test_response_cache.py tests/test_response_cache_workflow.py tests/test_response_cache_api.py tests/test_response_cache_evaluation.py tests/test_response_cache_benchmark.py tests/test_health.py tests/test_http_api.py
## Compatibility alias for the Inspector fidelity gate.
m7-check: inspector-check
## Compatibility alias for the consolidated qualification gate.
m8-check: qualification-check
## Compatibility alias for the release-package gate.
m9-check: release-check
