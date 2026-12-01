"""Finance-owned App Platform integration interface.

The package validates application-scoped Platform Integration Bundles and constructs complete
Finance Application Handoff Requests. It performs no provider discovery, infrastructure execution,
Platform State access, registration, or external mutation.
"""

from ai_finance_assistant.platform_integration.handoff import (
    ApplicationHandoffRequest,
    FinanceAttachmentReadback,
    FinanceInfrastructureIntegrationInput,
    HandoffIntent,
    PlatformIntegrationBundle,
    build_application_handoff_request,
    build_infrastructure_integration_input,
    canonical_document_bytes,
    consume_finance_attachment_readback,
    consume_platform_integration_bundle,
    document_digest,
)

__all__ = [
    "ApplicationHandoffRequest",
    "FinanceAttachmentReadback",
    "FinanceInfrastructureIntegrationInput",
    "HandoffIntent",
    "PlatformIntegrationBundle",
    "build_application_handoff_request",
    "build_infrastructure_integration_input",
    "canonical_document_bytes",
    "consume_finance_attachment_readback",
    "consume_platform_integration_bundle",
    "document_digest",
]
