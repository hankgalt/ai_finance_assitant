---
status: accepted
owner_bootstrap_lifecycle: superseded by ADR-034
---

# ADR-032: Platform Identity authenticates; Finance Principals authorize

ADR-034 supersedes the owner-bootstrap lifecycle described below. The Platform Identity and
Finance authorization boundary remains accepted.

For the App Platform route, use the platform's required Verified Identity Context as the
authentication input while retaining Finance-owned Application Principals, roles, status, resource
ownership, and authorization. Platform Membership is only
coarse admission to restricted routes. It never creates a Finance Principal and never grants an
owner/viewer role, administrative permission, provider right, or access to another Principal's
data.

M12 through M14 deliberately restrict Platform Membership to the intended owner and additionally
require the retained active Finance owner Principal. The current product does not implement the
per-Principal market-data Feature Entitlement or vary frontend feature visibility by Principal.
Once the Live Provider Capability is active and the `live` Deployment Environment Profile is
selected, the
admitted owner receives the complete implemented feature set; unknown, disabled, and non-owner
identities are denied at the application boundary. A future Feature Entitlement applies only to
market-data-backed features; model and news-provider access is not governed by that permission. It
and broader Principal admission require separate future requirements, design, implementation, and
qualification.

The Shared Edge removes any visitor-supplied identity value and sends a short-lived ES256 assertion
in `X-Comfforts-Verified-Identity`, bound to the exact platform issuer and
`urn:comfforts:app-platform:audience:finance-assistant`. Both `web` and `api` attachments must
independently validate contract version, signature, issuer, audience, subject, issued/expiry times,
30-second maximum clock skew, and key identifier. Public JWKS may be cached for at most 15 minutes;
an unknown key triggers one refresh and unavailable or stale verification material fails closed.
The frontend therefore becomes a small verifying runtime rather than an unauthenticated static
Nginx origin. Platform logout is authoritative for the Platform Session; Finance does not create a
competing platform-session logout.

Finance derives an immutable Application Principal from the verified platform issuer and subject.
Email is optional display metadata and is neither required in the assertion nor used to select,
transfer, or authorize a Principal. The new empty store permits exactly one owner bootstrap: it
requires the restricted route, the reviewed owner-only Platform Member baseline, an empty Principal
table, and an explicit single-use Finance bootstrap setting; it creates the owner atomically and
disables bootstrap after readback. Later identities are denied until Finance explicitly provisions
their Principal. Disabling either the Platform Member or the Finance Principal denies access at
that boundary without reassigning or silently deleting retained data.

Retain the Candidate-created owner Principal into Accepted Source staging and delete only
qualification-created product data. Reopening bootstrap after route activation was rejected
because it creates an avoidable ownership-transfer risk. Email-based automatic owner/viewer
admission was rejected because the Version 2 platform assertion deliberately omits email and
because membership and application authorization are separate domains. The historical IAP adapter
may remain for M11 evidence and bounded compatibility tests, but it is not an accepted identity
path for the App Platform route.
