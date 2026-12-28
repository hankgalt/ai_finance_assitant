"""M12 repeatable App Platform Candidate operator workflow contract."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
WIZARD = REPO_ROOT / "infrastructure/terraform/scripts/app-platform-candidate.sh"
KNOWLEDGE_WIZARD = REPO_ROOT / "infrastructure/terraform/scripts/finance-knowledge-release.sh"
DATABASE_PRIVILEGE_WRAPPER = (
    REPO_ROOT / "infrastructure/terraform/scripts/app-platform-database-privileges.sh"
)
REFERENCE_WIZARD = REPO_ROOT / "infrastructure/terraform/scripts/release-shared-knowledge.sh"


def _write_executable(path: Path, content: str) -> None:
    """Create one executable test adapter with exact supplied content."""

    path.write_text(content, encoding="utf-8")
    path.chmod(0o700)


def _library(document: str) -> str:
    return document.split("# STAGES:", maxsplit=1)[0]


def test_candidate_wizard_uses_the_unchanged_shared_library_and_six_stages() -> None:
    wizard = WIZARD.read_text(encoding="utf-8")
    reference = REFERENCE_WIZARD.read_text(encoding="utf-8")

    assert _library(wizard) == _library(reference)
    assert "TOTAL_STAGES=6" in wizard
    assert wizard.count('\nstage "') == 6
    assert os.access(WIZARD, os.X_OK)
    syntax = subprocess.run(
        ["bash", "-n", str(WIZARD)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert syntax.returncode == 0, syntax.stderr


@pytest.mark.parametrize("visibility", [None, "listed", "unlisted", "public"])
def test_candidate_make_workflow_forwards_visibility_and_reads_private_intent_result(
    tmp_path: Path,
    visibility: str | None,
) -> None:
    """Run the public Make entry point with fake delegates and an isolated operator record."""

    make = shutil.which("make")
    assert make is not None
    repository = tmp_path / "repository"
    script = repository / "infrastructure/terraform/scripts/app-platform-candidate.sh"
    script.parent.mkdir(parents=True)
    _write_executable(script, WIZARD.read_text(encoding="utf-8"))
    shutil.copyfile(REPO_ROOT / "Makefile", repository / "Makefile")
    bundle = tmp_path / "integration-bundle.v3.json"
    bundle.write_text("{}\n", encoding="utf-8")
    tools = tmp_path / "bin"
    tools.mkdir()
    deployment_id = "20261205T120000Z-aaaaaaaaaaaa-r32"
    record_directory = f"staging/candidate/{deployment_id}"
    make_adapter = """#!/usr/bin/env bash
set -euo pipefail
printf 'fake Finance delegate called\\n'
case " $* " in
  *" app-platform-candidate-runs-preflight "*)
    for argument in "$@"; do
      case "$argument" in
        PREFLIGHT_RESULT_FILE=*)
          exit 91
          ;;
      esac
    done
    ;;
  *" app-platform-deployment-intent "*)
    emit_result() {
      printf '{"deployment_id":"%s","record_directory":"%s",' \
        "$FAKE_DEPLOYMENT_ID" "$FAKE_RECORD_DIRECTORY"
      printf '"provider_mode":"credential_free","model_mode":"credential_free"}\\n'
    }
    result_file=""
    for argument in "$@"; do
      case "$argument" in
        DEPLOYMENT_INTENT_RESULT_FILE=*)
          result_file=${argument#DEPLOYMENT_INTENT_RESULT_FILE=}
          ;;
      esac
    done
    mkdir -p "$FAKE_REPO_ROOT/.operator-records/$FAKE_RECORD_DIRECTORY/handoff"
    printf 'make: Entering directory presentation noise\\n'
    printf 'Create this exact deployment intent? [y/N] y\\n'
    if [[ -n "$result_file" ]]; then
      umask 077
      emit_result > "$result_file"
    else
      emit_result
    fi
    ;;
  *" app-platform-handoff-create "*)
    for argument in "$@"; do
      case "$argument" in
        CATALOGUE_VISIBILITY=*) printf 'Handoff argument %s\\n' "$argument" ;;
      esac
    done
    handoff="$FAKE_REPO_ROOT/.operator-records/$FAKE_RECORD_DIRECTORY/handoff"
    printf '{}\\n' > "$handoff/application-handoff-request.v1.json"
    ;;
esac
"""
    _write_executable(tools / "make", make_adapter)
    for tool in ("git", "gh", "gcloud", "terraform", "docker"):
        _write_executable(tools / tool, "#!/usr/bin/env bash\nexit 0\n")
    environment = dict(os.environ)
    environment.pop("CATALOGUE_VISIBILITY", None)
    environment.pop("MAKEFLAGS", None)
    environment["FAKE_DEPLOYMENT_ID"] = deployment_id
    environment["FAKE_RECORD_DIRECTORY"] = record_directory
    environment["FAKE_REPO_ROOT"] = str(repository)
    environment["PATH"] = f"{tools}{os.pathsep}{environment['PATH']}"

    arguments = [
        make,
        "--no-print-directory",
        "app-platform-candidate",
        "QUALIFICATION_KIND=candidate",
        "TARGET_ENVIRONMENT=staging",
        f"INTEGRATION_BUNDLE={bundle}",
        "INTEGRATION_BUNDLE_DIGEST=sha256:" + "a" * 64,
    ]
    if visibility is not None:
        arguments.append(f"CATALOGUE_VISIBILITY={visibility}")
    completed = subprocess.run(
        arguments,
        cwd=repository,
        input="\n",
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )

    if visibility == "public":
        assert completed.returncode == 2, completed.stdout + completed.stderr
        assert "CATALOGUE_VISIBILITY must be listed or unlisted" in completed.stderr
        assert "fake Finance delegate called" not in completed.stdout
        return

    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "make: Entering directory presentation noise" in completed.stdout
    assert f"Handoff argument CATALOGUE_VISIBILITY={visibility or ''}\n" in completed.stdout
    assert f"Deployment ID: {deployment_id}" in completed.stdout
    assert "Setup complete" in completed.stdout


def test_finance_knowledge_wizard_uses_the_shared_library_and_eight_stages() -> None:
    """Keep the standalone credential-sensitive journey on the reviewed wizard interface."""

    wizard = KNOWLEDGE_WIZARD.read_text(encoding="utf-8")
    reference = REFERENCE_WIZARD.read_text(encoding="utf-8")

    assert _library(wizard) == _library(reference)
    assert "TOTAL_STAGES=8" in wizard
    assert wizard.count('\nstage "') == 8
    assert os.access(KNOWLEDGE_WIZARD, os.X_OK)
    syntax = subprocess.run(
        ["bash", "-n", str(KNOWLEDGE_WIZARD)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert syntax.returncode == 0, syntax.stderr


def test_candidate_wizard_orders_only_finance_owned_handoff_preparation() -> None:
    wizard = WIZARD.read_text(encoding="utf-8")
    ordered = [
        'stage "Preflight the exact Finance source and project"',
        'stage "Create the immutable Finance deployment intent"',
        'stage "Import the prerequisite Platform Integration Bundle"',
        'stage "Create the exact Finance source images"',
        'stage "Prepare Finance application assets for handoff"',
        'stage "Compile the Finance handoff"',
    ]
    positions = [wizard.index(value) for value in ordered]
    assert positions == sorted(positions)
    for command in (
        "app-platform-candidate-runs-preflight",
        "app-platform-deployment-intent",
        "app-platform-bundle-import",
        "app-platform-source-images-create",
        "deploy-prepare-finance",
        "app-platform-handoff-create",
    ):
        assert command in wizard
    for platform_command in (
        "platform-connect-project",
        "application-integration-check",
        "platform-outputs",
        "application-handoff-check",
        "platform-register",
        "platform-generation-status",
        "platform-status",
        "bootstrap-owner",
        "app-platform-registration-verify",
    ):
        assert platform_command not in wizard
    assert 'make -C "$APPS_PLATFORM_REPOSITORY"' not in wizard
    assert "APPS_PLATFORM_REPOSITORY" not in wizard
    assert "gh workflow run" not in wizard
    assert "gh auth token" not in wizard
    assert "INTEGRATION_BUNDLE=$3" in wizard
    assert "INTEGRATION_BUNDLE_DIGEST=$4" in wizard
    assert 'QUALIFICATION_KIND="$QUALIFICATION_KIND"' in wizard
    assert "INTEGRATION_INPUT=" not in wizard
    assert "PROJECTION=" not in wizard
    assert "operator_cli compile-handoff" not in wizard


def test_candidate_wizard_continues_live_through_checkpoint_5_preparation() -> None:
    """Use the shared bundle, preparation, and handoff path for a resolved live profile."""

    wizard = WIZARD.read_text(encoding="utf-8")
    intent = wizard.index('stage "Create the immutable Finance deployment intent"')
    bundle = wizard.index('stage "Import the prerequisite Platform Integration Bundle"')
    prepare = wizard.index('stage "Prepare Finance application assets for handoff"')
    handoff = wizard.index('stage "Compile the Finance handoff"')

    assert intent < bundle < prepare < handoff
    assert 'if [[ "$RESOLVED_PROVIDER_MODE" == "live" ]]' not in wizard


def test_deploy_prepare_finance_is_the_shared_handoff_readiness_flow() -> None:
    """Expose one ordered resumable Finance preparation surface used by the Candidate wizard."""

    wizard = WIZARD.read_text(encoding="utf-8")
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("deploy-prepare-finance:\n", maxsplit=1)[1].split("\n\n", maxsplit=1)[0]
    ordered = [
        "app-platform-image-retention-guard",
        'TERRAFORM_LAYER="bootstrap"',
        'TERRAFORM_LAYER="delivery"',
        "app-platform-images-publish",
        "app-platform-image-retention-cleanup",
        'TERRAFORM_LAYER="foundation"',
        "finance-knowledge-release",
        "app-platform-database-privileges",
        "app-platform-migrate",
        "app-platform-live-provider-capability-activate",
        "app-platform-attachment-resolution",
        'TERRAFORM_LAYER="attachments"',
        "app-platform-attachments-readback",
    ]

    positions = [target.index(value) for value in ordered]
    assert positions == sorted(positions)
    assert target.count('DEPLOYMENT_ID="$(DEPLOYMENT_ID)"') == len(ordered)
    assert "app-platform-handoff-create" not in target
    assert "app-platform-candidate" not in target
    assert "platform-register" not in target
    assert wizard.count('deploy-prepare-finance DEPLOYMENT_ID="$DEPLOYMENT_ID"') == 1
    assert "app-platform-layer-deploy" not in wizard
    assert "finance-knowledge-release" not in wizard
    assert "app-platform-attachments-readback" not in wizard


def test_standalone_handoff_make_task_uses_the_candidate_common_flow() -> None:
    """Keep staged and end-to-end operation on one approval and idempotence interface."""

    wizard = WIZARD.read_text(encoding="utf-8")
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-handoff-create:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert 'make -C "$REPO_ROOT" app-platform-handoff-create' in wizard
    assert "create-app-platform-handoff.sh" in target


def test_live_provider_capability_target_uses_shared_source_and_project_guards() -> None:
    """Expose checkpoint 4 as one exact-transaction metadata-only operator surface."""

    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-live-provider-capability-activate:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert 'test -n "$(DEPLOYMENT_ID)"' in target
    assert "app-platform-source-check" in target
    assert "platform-connect-check" in target
    assert "finance_assistant_infrastructure.capability_activation" in target
    assert "secrets versions access" not in target
    assert "secretAccessor" not in target


def test_candidate_wizard_uses_the_shared_exact_source_preflight() -> None:
    """Keep branch, authentication, project, and Terraform checks behind one Make surface."""

    wizard = WIZARD.read_text(encoding="utf-8")
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-candidate-preflight:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert 'make app-platform-candidate-runs-preflight "${PREFLIGHT_ARGUMENTS[@]}"' in wizard
    assert "PREFLIGHT_RESULT_FILE" not in wizard
    assert '"PREFLIGHT_RECORD_APPROVED=true"' in wizard
    assert "RESOLVED_PROVIDER_MODE=$(jq -er '.provider_mode' \"$INTENT_RESULT\")" in wizard
    assert "finance_assistant_infrastructure.candidate_preflight" in target
    assert '--qualification-kind "$(QUALIFICATION_KIND)"' in target
    assert "--result-file" not in target
    assert "--result-write-approved" in target
    assert "--provider-mode" not in target
    assert "--model-mode" not in target
    assert "${PROVIDER_MODE:-}" not in wizard
    assert "${MODEL_MODE:-}" not in wizard
    assert "--live-provider-requirements-file" not in target
    assert "--predecessor-activation-record-file" not in target
    assert "$(MAKE) app-platform-infrastructure-check" in target


def test_candidate_wizard_uses_shared_intent_bound_image_tasks() -> None:
    """Keep source creation and Finance registry publication independently repeatable."""

    wizard = WIZARD.read_text(encoding="utf-8")
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    source_target = makefile.split("app-platform-source-images-create:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    publish_target = makefile.split("app-platform-images-publish:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    prepare_target = makefile.split("deploy-prepare-finance:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert 'app-platform-source-images-create DEPLOYMENT_ID="$DEPLOYMENT_ID"' in wizard
    assert 'app-platform-images-publish DEPLOYMENT_ID="$(DEPLOYMENT_ID)"' in prepare_target
    assert "finance_assistant_infrastructure.source_images" in source_target
    assert "finance_assistant_infrastructure.image_publication" in publish_target
    assert "$(MAKE) platform-connect-check" in publish_target


def test_candidate_wizard_uses_the_resumable_layer_deployment_interface() -> None:
    """Keep all four Terraform layers on the same staged and end-to-end interface."""

    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-layer-deploy:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    prepare_target = makefile.split("deploy-prepare-finance:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert prepare_target.count("app-platform-layer-deploy") == 4
    assert 'TERRAFORM_LAYER="bootstrap"' in prepare_target
    assert 'TERRAFORM_LAYER="delivery"' in prepare_target
    assert 'TERRAFORM_LAYER="foundation"' in prepare_target
    assert 'TERRAFORM_LAYER="attachments"' in prepare_target
    assert "run_layer()" not in prepare_target
    assert "finance_assistant_infrastructure.layer_deployment" in target
    assert "$(MAKE) platform-connect-check" in target
    assert prepare_target.index("app-platform-images-publish") < prepare_target.index(
        'TERRAFORM_LAYER="foundation"'
    )


def test_candidate_wizard_delegates_to_standalone_knowledge_release() -> None:
    """Keep staged and end-to-end knowledge release on one resumable operator interface."""

    wizard = WIZARD.read_text(encoding="utf-8")
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("finance-knowledge-release:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    prepare_target = makefile.split("deploy-prepare-finance:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert 'finance-knowledge-release DEPLOYMENT_ID="$(DEPLOYMENT_ID)"' in prepare_target
    assert "finance-knowledge-release.sh" in target
    assert "$(MAKE) platform-connect-check" in target
    assert "ai_finance_assistant.knowledge.release" not in wizard
    assert "gcloud secrets versions access" not in wizard
    assert "ask_secret" not in wizard.split("# STAGES:", maxsplit=1)[1]


def test_candidate_wizard_bootstraps_database_privileges_before_migration() -> None:
    """Keep temporary Data API elevation separate, explicit, and ordered before migration."""

    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    privileges_target = makefile.split("app-platform-database-privileges:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    migration_target = makefile.split("app-platform-migrate:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    prepare_target = makefile.split("deploy-prepare-finance:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    knowledge = prepare_target.index("finance-knowledge-release")
    privileges = prepare_target.index("app-platform-database-privileges")
    migration = prepare_target.index("app-platform-migrate")
    assert knowledge < privileges < migration
    assert "app-platform-database-privileges.sh" in privileges_target
    assert "$(MAKE) platform-connect-check" in privileges_target
    assert "finance_assistant_infrastructure.migration_operator" in migration_target
    assert "app-platform-database-privileges" not in migration_target


def test_database_privilege_wrapper_preserves_the_application_infrastructure_seam() -> None:
    """Render application SQL outside the independent infrastructure package."""

    wrapper = DATABASE_PRIVILEGE_WRAPPER.read_text(encoding="utf-8")

    assert os.access(DATABASE_PRIVILEGE_WRAPPER, os.X_OK)
    assert "ai_finance_assistant.persistence.privileges" in wrapper
    assert "finance_assistant_infrastructure.database_privileges_operator" in wrapper
    assert "TEMP_DIR=$(mktemp -d" in wrapper
    assert "umask 077" in wrapper
    assert "trap cleanup EXIT" in wrapper
    assert "finance_assistant_infrastructure.source_check" in wrapper
    assert "MIGRATION_ROLE=${MIGRATION_EMAIL%.gserviceaccount.com}" in wrapper
    assert "RUNTIME_ROLE=${RUNTIME_EMAIL%.gserviceaccount.com}" in wrapper
    assert "RETENTION_ROLE=${RETENTION_EMAIL%.gserviceaccount.com}" in wrapper
    assert "--policy-file" in wrapper
    assert "--verification-file" in wrapper
    syntax = subprocess.run(
        ["bash", "-n", str(DATABASE_PRIVILEGE_WRAPPER)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert syntax.returncode == 0, syntax.stderr


def test_finance_knowledge_wizard_never_accepts_or_persists_key_payloads() -> None:
    """Require direct Secret Manager entry and process-only access for both Qdrant keys."""

    stages = KNOWLEDGE_WIZARD.read_text(encoding="utf-8").split("# STAGES:", maxsplit=1)[1]

    assert "ask_secret" not in stages
    assert "--data-file" not in stages
    assert "write_env QDRANT" not in stages
    assert "set_secret" not in stages
    assert "paste the key directly into Secret Manager" in stages
    assert "gcloud secrets versions access" in stages
    assert "--release-api-key-file <(" in stages
    assert "--runtime-api-key-file <(" in stages
    assert 'document_kind: "finance-knowledge-release-operation"' in stages
    assert "secret_payloads_recorded: false" in stages
    assert 'make -C "$REPO_ROOT" qdrant-up' in stages
    assert 'make -C "$REPO_ROOT" knowledge-finance' in stages
    assert 'make -C "$REPO_ROOT" knowledge-tax' in stages
    assert 'make -C "$REPO_ROOT" knowledge-validate' in stages
    assert "qualified_release_key_revocation_pending" in stages
    assert "qualified_release_secret_cleanup_pending" in stages
    assert "record-secret-destroyed" in stages
    assert 'RUNTIME_SECRET_ID="finance-staging-qdrant-runtime-api-key"' in stages
    assert 'RELEASE_SECRET_ID="finance-staging-qdrant-release-api-key"' in stages
    assert 'say "Runtime Qdrant API key name: $RUNTIME_SECRET_ID"' in stages
    assert 'say "Release Qdrant API key name: $RELEASE_SECRET_ID"' in stages
    assert "Create $key_description named $secret_id" in stages
    assert "ask QDRANT_RUNTIME_KEY_NAME" not in stages
    assert "ask QDRANT_RELEASE_KEY_NAME" not in stages
    assert (
        'select_or_create_version "$RELEASE_SECRET_ID" "release-key" \\\n'
        '    "a short-lived cluster-wide manage/write release key with an explicit expiration" '
        "false"
    ) in stages


def test_finance_knowledge_wizard_accepts_the_intent_selected_runtime_profile() -> None:
    """Keep knowledge release provider-independent for credential-free and live intents."""

    stages = KNOWLEDGE_WIZARD.read_text(encoding="utf-8").split("# STAGES:", maxsplit=1)[1]
    profile_gate = stages.split('jq -e --arg qualification "$QUALIFICATION_KIND"', maxsplit=1)[
        1
    ].split('warn "runtime profile is invalid"', maxsplit=1)[0]

    assert '--arg provider_mode "$PROVIDER_MODE"' in profile_gate
    assert '--arg model_mode "$MODEL_MODE"' in profile_gate
    assert ".provider_mode == $provider_mode" in profile_gate
    assert ".model_mode == $model_mode" in profile_gate
    assert '.provider_mode == "credential_free"' not in profile_gate
    assert '.model_mode == "credential_free"' not in profile_gate


def test_finance_knowledge_wizard_reuses_digest_qualified_release_without_rebuilding() -> None:
    """Prefer verified shared knowledge while retaining the complete fresh-release fallback."""

    stages = KNOWLEDGE_WIZARD.read_text(encoding="utf-8").split("# STAGES:", maxsplit=1)[1]
    discover = stages.index("ai_finance_assistant.knowledge.release_reuse discover")
    bind = stages.index("ai_finance_assistant.knowledge.release_reuse bind")
    build = stages.index('make -C "$REPO_ROOT" knowledge-finance')
    release = stages.index("ai_finance_assistant.knowledge.release \\\n")

    assert discover < bind < build < release
    assert "Reuse this digest-qualified knowledge release for the current deployment?" in stages
    assert 'REUSE_SELECTED="true"' in stages
    assert '--runtime-api-key-file <(gcloud secrets versions access "$RUNTIME_VERSION"' in stages
    bind_command = stages[bind : stages.index('stage "Build and validate', bind)]
    assert "--release-api-key-file" not in bind_command
    assert 'if [[ "$REUSE_SELECTED" == "true" ]]' in stages
    assert 'if [[ "$CURRENT_EVIDENCE_STATUS" == "absent" ]]' in stages


def test_candidate_wizard_stops_at_the_platform_handoff_boundary() -> None:
    stages = WIZARD.read_text(encoding="utf-8").split("# STAGES:", maxsplit=1)[1]

    assert "Stop here. Switch manually to the App Platform operator identity" in stages
    assert 'say "Application Handoff Request: $HANDOFF_REQUEST"' in stages
    assert "platform-register" not in stages
    assert "bootstrap-owner" not in stages
    assert "playwright.deployment.config.ts" not in stages


def test_candidate_make_target_requires_the_prerequisite_platform_bundle() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-candidate:\n", maxsplit=1)[1].split("\n\n", maxsplit=1)[0]

    assert 'test -n "$(INTEGRATION_BUNDLE)"' in target
    assert 'test -f "$(INTEGRATION_BUNDLE)"' in target
    assert 'test -n "$(INTEGRATION_BUNDLE_DIGEST)"' in target
    assert '"$(QUALIFICATION_KIND)"' in target
    assert '"$(TARGET_ENVIRONMENT)"' in target
    assert '"$(abspath $(INTEGRATION_BUNDLE))"' in target
    assert '"$(INTEGRATION_BUNDLE_DIGEST)"' in target


def test_deployment_intent_make_target_forwards_optional_private_result_file() -> None:
    """Keep the wizard-to-CLI machine channel explicit without changing standalone operation."""

    completed = subprocess.run(
        [
            "make",
            "-n",
            "--no-print-directory",
            "app-platform-deployment-intent",
            "QUALIFICATION_KIND=candidate",
            "TARGET_ENVIRONMENT=staging",
            "DEPLOYMENT_INTENT_RESULT_FILE=/tmp/finance-intent-result.json",
        ],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert "--result-file" in completed.stdout
    assert "/tmp/finance-intent-result.json" in completed.stdout


def test_deployment_intent_make_target_hides_internal_cli_plumbing() -> None:
    """Start the operator experience at the bounded readiness review, not the Python command."""

    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-deployment-intent:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    cli_recipe = next(
        line
        for line in target.splitlines()
        if "finance_assistant_infrastructure.deployment_cli" in line
    )

    assert cli_recipe.startswith("\t@")


def test_preflight_make_target_leaves_profile_and_records_to_execution() -> None:
    """Keep modes, configuration, and predecessor discovery inside deployment execution."""

    base = [
        "make",
        "-n",
        "--no-print-directory",
        "app-platform-candidate-preflight",
        "QUALIFICATION_KIND=candidate",
    ]
    completed = subprocess.run(
        base,
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert "--provider-mode" not in completed.stdout
    assert "--model-mode" not in completed.stdout
    assert "--live-provider-requirements-file" not in completed.stdout
    assert "--predecessor-activation-record-file" not in completed.stdout
    assert "--result-file" not in completed.stdout
    assert "PREFLIGHT_RESULT_FILE" not in completed.stdout


def test_preflight_make_target_does_not_require_a_result_consumer() -> None:
    """Keep the established direct preflight command free of transport-only parameters."""

    completed = subprocess.run(
        [
            "make",
            "-n",
            "--no-print-directory",
            "app-platform-candidate-preflight",
            "QUALIFICATION_KIND=dirty",
        ],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert "PREFLIGHT_RESULT_FILE is required" not in completed.stdout
    assert (
        "--result-file"
        not in completed.stdout.split("make app-platform-infrastructure-check", maxsplit=1)[0]
    )
    assert (
        "--result-write-approved"
        not in completed.stdout.split("make app-platform-infrastructure-check", maxsplit=1)[0]
    )


def test_full_candidate_wizard_alone_inherits_preflight_record_approval() -> None:
    """Skip the second approval only when the enclosing wizard owns the complete run."""

    completed = subprocess.run(
        [
            "make",
            "-n",
            "--no-print-directory",
            "app-platform-candidate-runs-preflight",
            "QUALIFICATION_KIND=dirty",
            "PREFLIGHT_RECORD_APPROVED=true",
        ],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    preflight = completed.stdout.split("make app-platform-infrastructure-check", maxsplit=1)[0]
    assert "--result-write-approved" in preflight


def test_preflight_make_target_hides_internal_cli_plumbing() -> None:
    """Start the operator experience at profile resolution rather than the Python invocation."""

    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-candidate-preflight:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    first_recipe_line = next(line for line in target.splitlines() if line.startswith("\t"))

    assert first_recipe_line.startswith("\t@")


def test_preflight_wrapper_hides_recursive_make_and_omits_empty_result_transport() -> None:
    """Keep wizard-only preflight approval out of later verification subprocesses."""

    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-candidate-runs-preflight:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    recursive_make = next(
        line for line in target.splitlines() if "$(MAKE) app-platform-candidate-preflight" in line
    )

    assert recursive_make.startswith("\t@")
    assert '\n\t\tPREFLIGHT_RESULT_FILE="$(PREFLIGHT_RESULT_FILE)"' not in target
    assert "$(if $(strip $(PREFLIGHT_RESULT_FILE))" not in target
    assert "\\n Resolving and validating the deployment profile...\\n" not in target
    assert "$(MAKE) verify PREFLIGHT_RECORD_APPROVED=" in target
    assert "$(MAKE) gcp-project-check PREFLIGHT_RECORD_APPROVED=" in target
