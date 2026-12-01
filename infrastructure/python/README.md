# Finance infrastructure Python package

This independently installable package owns Finance GCP project operations, credential-free
Terraform plan qualification, GCP project readback, and fail-before-destruction guards. It is the
designated home for the Slice 4 Cloud Run attachment definitions and provider-readback adapters,
which are not yet implemented. It depends only on infrastructure-specific libraries and never
imports the FastAPI/LangGraph application package.

The package manages only the greenfield Finance Application State selected by M12. It does not
import, migrate, reconcile, destroy, or clean resources, Terraform state, Principals, data, OAuth,
DNS, or identifiers from the former M11 deployment. That historical deployment remains regression
input; any former-project operation remains gated by M14.

Application-owned Platform Integration Bundle validation and Application Handoff Request
construction remain under `backend/src/ai_finance_assistant/platform_integration/`. The two
packages exchange only bounded, versioned, non-secret documents under `contracts/deployment/`.
