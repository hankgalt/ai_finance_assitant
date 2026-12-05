# Error handling and diagnostic logging standard

Status: **Adopted**

## Scope

This standard applies to external interaction adapters, exception translation, operator and
service entry points, diagnostic logging, and debug output. It distinguishes expected operational
refusals from unexpected software or dependency failures.

## Terms

- **Expected failure:** A documented unsuccessful outcome such as invalid input, unavailable
  authentication, a refused operation, or a known provider status.
- **Unexpected error:** An exception outside the documented outcome contract of the current
  boundary.
- **External interaction boundary:** Repository-owned code that directly invokes a filesystem,
  process, network, database, provider SDK, environment, parser, or framework interface.
- **Entry point:** The outer CLI, worker, controller, request handler, or scheduled-task boundary
  that presents the final outcome.

## Boundary rules

1. An external interaction boundary **MUST** classify every unsuccessful outcome as expected or
   unexpected.
2. An expected failure **MUST** become a bounded domain error or documented result. It **MUST NOT**
   be logged as an unexpected error.
3. An unexpected error **MUST** be recorded at the first repository-owned boundary that can
   classify it, then raised as the package's canonical `UnexpectedError` equivalent using native
   exception chaining.
4. The diagnostic record **MUST** be emitted exactly once. Higher layers **MUST NOT** log an
   already-recorded `UnexpectedError` again. A shared recording helper given the package's
   canonical recorded error **MUST** return that same error unchanged and emit no additional record.
5. Orchestration and domain methods **MUST NOT** catch broadly merely to log and re-raise. They may
   translate a known error or add safe context when they own a distinct boundary.
6. A runtime package **MUST** expose one canonical unexpected-error type. Independently installable
   packages may own equivalent local types rather than introduce a cross-package dependency.
7. The unexpected-error type **MUST** retain the original exception as its cause and expose only a
   diagnostic identifier, component, operation, and operator-safe message. It **MUST NOT** copy the
   raw exception message into its public text.
8. A repository-owned external-call adapter **MUST** handle documented results and known exception
   types first, then use a final `Exception`-equivalent handler around the direct external call to
   classify every other software or dependency exception as unexpected at that boundary. It
   **MUST NOT** rely on an entry-point safety net to record an exception it could classify itself.
9. A boundary catch-all **MUST NOT** catch language interrupt, cancellation, intentional-exit, or
   other `BaseException`-equivalent control-flow signals. An adapter that has not yet adopted the
   canonical diagnostic interface **MUST** re-raise an otherwise unexpected exception unchanged
   rather than misclassify it as an expected domain refusal.

## Diagnostic record

Every unexpected-error record **MUST** contain:

- a unique diagnostic identifier;
- component and operation;
- safe exception type;
- timestamp and available request, task, or execution correlation identifier; and
- the configured debug posture.

The record **MUST** be emitted at error severity. Normal mode **MUST** omit the raw exception
message, stack, external payload, and provider output. When development debug mode is explicitly
enabled, the first recording boundary **MUST** additionally print the original chained traceback,
including the raw exception message, without sanitizing or rewriting it.

A documented non-success result returned by an external provider is an expected failure, not an
unexpected exception. Normal diagnostics **MUST** keep that result bounded. An adapter that offers
provider-error debugging **MAY** print the original failed provider channel only when development
debug is explicitly enabled. It **MUST** label that output as unsanitized, **MUST NOT** reflect a
successful provider payload, and **MUST** preserve the domain error/result used by higher layers.

## Entry-point behavior

1. The entry point **MUST** present expected domain errors as bounded operator or user refusals.
2. The entry point **MUST** present an already-recorded `UnexpectedError` using its safe message and
   diagnostic identifier without logging it again.
3. The entry point **MUST** retain a final unclassified-exception safety net. If an exception reaches
   it without prior classification, the entry point becomes the terminal recording site, records
   the exception once, and returns a safe failure outcome. This does not make the entry point an
   external interaction boundary.
4. Expected and unexpected failures **SHOULD** use distinct documented exit codes or result states.
5. Language cancellation, interrupt, and intentional-exit signals **MUST** retain their native
   control flow unless the owning runtime explicitly requires otherwise.

## Security

- Outside development debug mode, credentials, tokens, cookies, assertions, secret values, private
  financial data, protected state, raw provider payloads, and unrestricted command output **MUST
  NOT** enter diagnostics.
- Development debug output is intentionally unsanitized and may expose any value present in an
  exception message, traceback, or failed provider response. It **MUST NOT** be enabled in
  production, shared terminals, retained CI output, or logs accessible beyond the active
  developer.
- Debug mode **MUST NOT** weaken application authorization or mutate runtime/provider behavior.
- External error text **MUST** be treated as untrusted data. Outside explicit development debug
  mode, logging structured safe fields is the default and reflecting raw text requires an explicit
  allow-list and test.
- User-facing output **MUST** provide the diagnostic identifier needed to correlate with the
  internal record without exposing internal details.

## Incremental adoption

Agents **MUST** apply this standard whenever they add or change an applicable external boundary,
error path, entry point, logger, or debug control. They **MUST** update the affected tests and
adjacent documentation in the same change. They **MUST NOT** expand a bounded task into a wholesale
retrofit; nonlocal gaps belong in separately authorized work.

## Verification

Applicable tests **MUST** prove:

- expected failures remain bounded and are not recorded as unexpected;
- an unforeseen `Exception`-equivalent raised by the direct external call is recorded by that
  boundary rather than deferred to an orchestration or entry-point safety net;
- an unexpected boundary exception produces one diagnostic record and one chained unexpected
  error;
- normal output contains neither raw exception detail nor a stack;
- debug output contains the original chained stack and raw exception messages;
- a provider-error debug interface exposes only failed provider output, only in explicit debug
  mode, while normal mode and successful calls reflect no raw provider payload;
- higher layers do not duplicate the diagnostic record;
- the entry-point safety net records an otherwise unclassified exception once; and
- interrupt and cancellation behavior passes through the boundary catch-all unchanged.
