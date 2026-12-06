# AI Finance Assistant glossary

**Account:** A user-declared financial container, such as a taxable brokerage account, traditional IRA, or Roth IRA. It is not an application login.

**Application Principal:** The immutable product identity of one authenticated person, derived from a verified identity-provider issuer and subject. Email is mutable admission and display metadata, not the Principal's identity or a financial Account.
_Avoid_: User email, login account, tenant email

**Accepted Source:** The exact Finance `main` revision reconciled and release-qualified in its
declared staging or production environment. Candidate evidence from any non-`main` branch does not
qualify the Accepted Source.

**App Platform:** The separately governed Comfforts platform that owns shared edge routing,
Platform Identity, project connection, and application-registration lifecycle. It does not own
Finance workloads or Application State.

**Application Attachment:** One Finance-owned workload target bound to a mount path and forwarding
mode in an App Platform Registration Generation. All attachments for one application activate or
roll back as one complete set.

**Application Handoff Request:** The Finance-authored, application-scoped declaration of the exact
validated attachment set requested for platform registration. It is derived from target readback
and is not a patch or Platform State.

**Finance Infrastructure Integration Input:** The closed, digest-bound, non-secret Finance
projection of one validated Platform Integration Bundle used by independently packaged
infrastructure tooling. It contains only the Platform source posture, application project, network,
caller, assertion-trust, and target-adapter facts required for Finance infrastructure; it is not
the Platform bundle, Platform State, registration authority, or a cloud-mutation approval.

**Finance Attachment Readback:** The Finance-normalized, non-secret proof emitted only after both
`api` and `web` Cloud Run targets pass exact ownership, revision, image, identity, network, ingress,
caller, and readiness validation. It is an input to handoff construction, not Platform State or a
registration decision.

**Application State:** Finance-owned infrastructure state, runtime configuration, secrets, and
product data used to operate Finance Assistant. It excludes App Platform's shared resources and
registration records.

**Application Release:** An immutable Finance deployment identity containing one exact source,
image set, **Deployment Environment Profile**, runtime requirements, attachment posture, and
handoff. It may reuse a qualified **Environment Foundation** and **Live Provider Capability**, but
has its own registration and qualification evidence.

**Agent:** One of the six named LangGraph specialists that interprets a request, selects allowed tools, and returns a structured result. An agent is not the authority for financial arithmetic.

**Collection version:** An immutable, validated snapshot of one logical knowledge base that can be activated or rolled back as a unit.

**Cash-flow summary:** A minimized, authorized deterministic summary of income, spending, surplus, trends, coverage, and warnings. It excludes raw transaction descriptions and is the only planned cash-flow shape available to Goal Planning.

**Cash-flow import profile:** A versioned mapping from a bank or credit-card export's columns and date, amount, sign, and category conventions to canonical cash-flow transaction fields. It does not imply a live connection to the financial institution.

**Candidate Source:** The exact Finance source identity evaluated on a branch other than `main`,
including a work branch or the integration branch. Candidate evidence remains truthful only for
that evaluated source and runtime identity, but a later staging **Application Release** or
qualification may select a successor source without invalidating or inheriting the earlier result.
The branch targeted by a pull request does not change this classification, and Candidate evidence
is never production authority.

**Compatibility Qualification:** Credential-free, non-mutating validation of Finance and platform
contracts, adapters, fixtures, and policies. It does not register Finance or prove a deployed
Candidate.

**Credential-Free Qualification Posture:** A temporary pre-live deployment posture using
deterministic providers to qualify application, identity, route, and product behavior without live
provider bindings. It remains suitable for CI, local development, and an explicitly selected
deployment, but is never an automatic fallback from a failed live provider.

**Deployment Environment Profile:** The immutable `credential_free` or `live` runtime selection
bound to one **Application Release**. It compiles to one valid model/provider-mode combination and
the exact runtime bindings required by that combination, including exactly one selected adapter for
each required live-provider role.
_Avoid_: Provider fallback, ambient runtime mode

**Deployment Intent:** An immutable, operator-approved Finance record binding one exact source
snapshot and publication posture, Finance project, target environment, operation kind, required
environment capabilities, derived workload label, and monotonic attachment revision. Candidate and
Release intents require clean published source; a **Dirty Test Deployment** may bind clean or
modified local source. Later plan, apply, readback, handoff, and qualification records refer to its
digest; they never update it.

**Dirty Test Deployment:** A staging-only operator transaction bound to an exact local-source
snapshot from any branch, whether clean or modified. It may exercise deployment and the complete
qualification journey diagnostically, but it must not persist a qualification result, satisfy a
Candidate or Release gate, or grant acceptance or production authority.
_Avoid_: Qualified dirty deployment, local Candidate

**Environment Foundation:** The durable Finance-owned project, infrastructure, Application State,
knowledge, connectivity, identities, and service boundary used by successive **Application
Releases**.

**Feature Entitlement:** A planned Finance-owned permission that would make market-data-backed
features usable by one **Application Principal**. Model- and news-backed features do not use this
permission.
_Avoid_: Provider account entitlement, deployment profile, current owner admission

**Live Provider Capability:** The durable environment-level provider accounts, rights, secrets,
IAM, budgets, adapter configuration, outbound-data policy, and readiness required for live-provider
features. It may remain installed while a `credential_free` **Deployment Environment Profile**
detaches its runtime bindings.

**Milestone Work Item:** One bounded unit of planned or delivered work within a milestone,
identified as `M12-W5`. It is planning metadata, not a machine transition or evidence identity.
_Avoid_: Slice, milestone slice

**Operator Record:** One immutable private document in a Finance deployment transaction. Operator
records establish approved intent and execution history, while Terraform/provider readback remains
authoritative for current cloud state and committed least-data evidence remains authoritative for a
qualification claim. Operator records, saved plans, expanded plan JSON, and private handoff
artifacts stay outside Git.

**Qualification-neutral Documentation Change:** A post-qualification committed change limited to
truthfully recording observed delivery status or evidence, maintaining documentation links and
indexes, correcting non-executable prose, or synchronizing a deterministic assertion that checks
only those documentation facts. It changes no requirement, accepted decision, evaluation semantic,
security control, public contract, product/evaluation test, fixture, dependency, build or workflow
input, infrastructure, runtime configuration, operator behavior, or machine evidence. It does not
invalidate the recorded qualification, inherit that qualification, or replace the exact qualified
source revision.

**Platform Source Authority:** App Platform's independent classification of the exact platform
revision named by a Platform Integration Bundle as `candidate` or `accepted`. It does not classify
the Finance source revision and does not itself grant Finance Release authority.

**Platform Qualification Status:** App Platform's independent `qualified` or `unqualified`
evidence posture for a Platform Integration Bundle. Finance Candidate Qualification may consume an
unqualified posture, while Finance Release Qualification requires a qualified posture.

**Coursework release:** The product release submitted for the capstone, including all mandatory rubric evidence.

**Evidence:** Source material and provenance used to support an educational or analytical statement.

**Evidence fingerprint:** A deterministic identity for the current retrieved Evidence used to qualify response reuse. It includes the active collection version and the ordered chunk identifiers and content hashes; it is not a substitute for the Evidence or its citations.

**Financial account:** See Account.

**Holding:** A position in a security or other asset within one Account at a stated quantity and currency.

**Goal projection:** A deterministic hypothetical calculation using explicit starting resources, contributions, horizon, return, inflation, and fee assumptions. It is an illustration, not a forecast or guarantee.

**Imported portfolio data:** User-supplied portfolio, account, and holding fields before external enrichment or calculation.

**Initial release:** The first usable product increment: six agents, investment portfolio analysis, education retrieval, market and news integrations, goal projections, web experiences, and execution inspection.

**Knowledge base:** A logical, source-governed body of content with its own metadata rules and collection versions. Finance Education and Tax Education are separate knowledge bases.

**Portfolio:** A user-defined set of one or more Accounts and their Holdings.

**Portfolio snapshot:** A time-specific analytical result created from imported portfolio data, provider-enriched security information, and deterministic calculations.

**Platform Identity:** The App Platform-authenticated issuer-and-subject identity delivered to a
registered application as a Verified Identity Context. Finance maps it to an Application Principal
and retains all application authorization.

**Platform Member:** A person admitted by App Platform to restricted platform routes. Platform
Membership is coarse admission, not a Finance role, Principal, entitlement, or resource grant.

**Owner bootstrap:** The one-time, operator-armed App Platform login ceremony that creates the
initial owner **Application Principal** in new, empty **Application State** and permanently consumes
its durable marker. It is distinct from ordinary login, **Platform Member** administration, and
later Principal administration.

**Owner bootstrap challenge:** A short-lived, one-use Finance value that binds an explicit
**Owner bootstrap** command to its browser completion. It authorizes only the initial-owner
ceremony and is not a **Platform Session** or reusable application credential.

**Platform Session:** The App Platform-owned authenticated browser session used for shared login and
logout. It is distinct from a Finance Session.

**Platform State:** App Platform-owned state for shared resources, project connections, admission,
identity delivery, routing, and registration lifecycle. Finance consumes published contracts and
does not read or mutate this state.

**Unrealized performance:** The price change of priced holdings against their imported cost basis at a snapshot's valuation date, with cost-basis coverage. It excludes income, cash flows, fees paid separately, and taxes, and is not a forecast.

**Private demonstration release:** A production-oriented release operated only in a controlled local or private environment for the owner and approved viewers. It is not a public multi-user deployment.

**Private Service Connect endpoint:** The Finance-owned regional internal address and forwarding
rule that map the Finance Cloud SQL service attachment into the exact App Platform Shared VPC
network and subnet selected by a validated Platform Integration Bundle. It is not an App
Platform-owned network resource, public database address, VPC peering, or service connection policy.

**Private multi-user deployment:** An internet-routable deployment that requires strong identity, admits only approved Application Principals, and isolates every Principal's resources. It is neither anonymous public access nor a public product launch.
_Avoid_: Public deployment, public app

**Pricing provenance:** The provider, retrieval time, market-data time, delay status, and cache status associated with a price.

**Durable provider cache:** A server-side store of normalized provider observations retained across application restarts for bounded reuse. It remains derived provider data with freshness and rights metadata, not an authoritative market-data warehouse.
_Avoid_: Market-data archive, source-of-truth price store

**Response cache:** An optional application-owned acceleration store for reusing an eligible, schema-validated model output within the same authorized Session scope and under exact version, policy, and Evidence filters. It is not a Run store, conversation memory, knowledge base, or source of financial truth.
_Avoid_: Answer database, agent memory

**Registration Generation:** An immutable App Platform projection of one application's complete
active attachment and route configuration. Activation and rollback operate on the generation as a
whole.

**Release Qualification:** Qualification bound to the exact Finance `main` source and runtime
identity evaluated in its declared staging or production environment. A later staging Release may
evaluate a successor without invalidating or inheriting that result. After live-provider enablement,
it evaluates the exact **Application Release**, **Deployment Environment Profile**, and required
capability posture. A
revision that exists only on a work or integration branch can run Candidate Qualification only,
even when its pull request targets `main`.

**Production hardening:** Controls required before operating as a public multi-user financial product, beyond the initial local release.

**Run:** One orchestrated execution of a user request. A Run has an execution identifier and belongs to a Session and Workflow.

**Security reference information:** Provider-supplied facts about an instrument, such as name, asset class, sector, currency, and expense ratio. It remains distinct from user input.

**Session:** An isolated conversational and application context belonging to one user context. A Session is either Active or Archived and can contain multiple Runs.

**Active Session:** The current mutable Session that may receive new Runs and artifacts. Clearing it means archiving it and opening a new Active Session.
_Avoid_: Current thread, live chat

**Archived Session:** A read-only historical Session retained until explicit permanent deletion or retention expiry. Its saved Runs and artifacts remain available for history views.
_Avoid_: Cleared Session, deleted Session

**Permanent Session deletion:** The irreversible cascade removal of an Archived Session, its owned artifacts, and checkpoint thread. An Active Session must be archived first.
_Avoid_: Clear Session, archive

**Source registry:** The governed inventory of permitted knowledge sources, their ownership or use terms, retrieval location, review cadence, and content status.

**Trace:** The privacy-filtered record of measured execution events for a Run. It excludes hidden model reasoning and sensitive payloads.

**Verified Identity Context:** A short-lived, signed, application-bound App Platform assertion that
both Finance attachments independently verify. It carries authentication context, not Finance
roles or entitlements.

**Workflow:** A versioned LangGraph definition that routes and coordinates Agents and deterministic modules.

