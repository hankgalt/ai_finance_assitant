"""Application-owned deployment contract modules."""

from ai_finance_assistant.deployment.app_platform import (
    ApplicationHandoffRequest,
    HandoffSelection,
    PlatformIntegrationBundle,
    build_application_handoff_request,
    canonical_document_bytes,
    consume_platform_integration_bundle,
    document_digest,
)
from ai_finance_assistant.deployment.detachment import (
    DestructionExpectation,
    DetachmentEvidence,
    DetachmentRefusal,
    require_current_detachment,
    run_guarded_target_destruction,
)
from ai_finance_assistant.deployment.gcp_project import (
    GcpProjectLifecycle,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectLifecycleResult,
    ProjectOperationError,
    ProjectReadback,
)

__all__ = [
    "ApplicationHandoffRequest",
    "DestructionExpectation",
    "DetachmentEvidence",
    "DetachmentRefusal",
    "GcpProjectLifecycle",
    "HandoffSelection",
    "PlatformIntegrationBundle",
    "ProjectConfiguration",
    "ProjectConfigurationError",
    "ProjectLifecycleResult",
    "ProjectOperationError",
    "ProjectReadback",
    "build_application_handoff_request",
    "canonical_document_bytes",
    "consume_platform_integration_bundle",
    "document_digest",
    "require_current_detachment",
    "run_guarded_target_destruction",
]
