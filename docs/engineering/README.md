# Engineering standards

This directory owns mandatory, cross-cutting implementation standards for repository code. These
standards define how code is changed; product requirements, architecture, milestone scope, and
operator authority remain in their existing documents.

## Adoption

- Apply a standard to new code and to every applicable execution path touched by a change.
- Correct an encountered violation when it is within the requested scope and can be verified with
  the same change.
- Do not start a repository-wide retrofit unless the owner explicitly scopes one. Record broader
  remediation separately rather than expanding the active change.
- Treat `MUST` and `MUST NOT` as acceptance requirements, `SHOULD` as the default requiring a stated
  reason to diverge, and `MAY` as optional.
- Repository-specific product, security, architecture, and release authority takes precedence when
  it imposes a stricter requirement.

## Standards

| Standard | Trigger |
|---|---|
| [Error handling and diagnostic logging](error_handling_and_diagnostic_logging.md) | External interactions, exception classification or propagation, operator entry points, logging, diagnostic identifiers, redaction, or debug behavior |
