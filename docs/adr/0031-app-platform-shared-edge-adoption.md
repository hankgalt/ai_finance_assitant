---
status: accepted
---

# ADR-031: Adopt App Platform shared edge with one complete attachment set

The Finance-owned IAP deployment recorded by ADR-030 is no longer serving, and its cloud resources
and DNS are owner-reported destroyed subject to a later residual audit. For the active external
deployment direction, adopt the separately governed Comfforts App Platform as the owner of shared
hostname routing, DNS/TLS, Google OAuth, Platform Sessions, restricted-member admission, assertion
signing and JWKS, the Shared VPC host, and immutable Registration Generations. This supersedes
ADR-030 only as the active deployment direction; ADR-030 and its M11 evidence remain immutable
historical truth.

Register one `finance-assistant` application at `/finance_assistant` with `restricted` admission,
required Identity Delivery, and the owner-only access policy defined by ADR-032. Its complete
desired attachment set contains root attachment `web`, mounted at `/` with `preserve`, and
additional attachment `api`, mounted at `/api` with `strip_application_prefix`. App Platform must
validate every target and activate or roll back the complete pair atomically; partial activation is
prohibited.

Finance supports both App Platform catalogue visibility values, `listed` and `unlisted`. New
Application Handoff Requests default to `unlisted`. The operator can select `listed` when approving
the immutable handoff. Listing publishes the application's catalogue title, summary, and route.
Admission, Identity Delivery, Platform membership, and Finance authorization apply independently.
Registration verification checks the exact visibility approved in the Finance handoff.

Finance consumes one application-scoped Platform Integration Bundle v3 and emits only Application
Handoff Request v1 after it has deployed and independently read back both targets. App Platform
compiles the Application Attachment Bundle v3 and Registration Intent v3, then projects them into
one immutable Application Registration and Registration Generation v2. Finance does not construct
or edit platform-compiled documents.

Registration transfers no workload ownership. Finance retains its project, Terraform state,
images, Cloud Run services, service accounts, scaling, probes, ingress configuration, target IAM,
secrets, Cloud SQL, Qdrant, provider rights, data lifecycle, deployment, rollback, and destruction.
App Platform retains only shared platform resources, project connection, target validation,
routing metadata, registration lifecycle, and Platform State. Finance destructive entry points
must fail before mutation while a current Registration Generation references either target and may
proceed only after exact detachment evidence accepted by the Finance lifecycle contract.

Each Finance attachment retains its provider-derived HTTPS `run.app` URI because Shared Edge
resolves and invokes that exact target at request time. The URI is not a public-access boundary:
Finance keeps internal-only ingress, prohibits broad Invoker grants, and grants only the exact
Platform edge caller the required target roles. A disabled, absent, or malformed target URI fails
Finance readback before handoff.

No external operation is authorized merely by this decision. Finance M12-W0 and the credential-free
implementation Work-Items require no App Platform repository change. Before Finance Candidate
deployment or registration, Finance must pin the exact consumed platform revision, applicable
platform/fixture generation, absence of any predecessor Finance generation, contract/schema
digests, integration-bundle digest, target stage, platform qualification, and separate
multi-attachment fixture qualification required by M12 and EVAL-21. Platform operator coordination
begins at Candidate Qualification rather than serving as a Finance authority prerequisite.

Extending the former Finance IAP edge was rejected because that edge is unavailable and would
duplicate platform-owned OAuth, session, routing, and DNS responsibilities. Combining frontend and
backend into one target was rejected because the product already has distinct workload and
privilege boundaries. Allowing independent attachment activation was rejected because one missing
or invalid target would expose a partially functioning and misleading product.
