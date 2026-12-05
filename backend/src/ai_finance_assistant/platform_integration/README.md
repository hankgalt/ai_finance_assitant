# Finance App Platform integration

This application-owned package validates the non-secret Platform Integration Bundle and constructs
the complete Application Handoff Request from exact Finance attachment readbacks. It also supplies
the validated trust configuration consumed by Finance identity operations.

The package does not execute Terraform or `gcloud`, discover provider state, register an
application, read Platform State, or own infrastructure lifecycle operations. Infrastructure
execution lives in `infrastructure/python/` and crosses this seam only through versioned,
non-secret documents under `contracts/deployment/`.
