# Repository engineering instructions

This file contains durable working rules for the repository. Product behavior, architecture,
delivery status, evidence gates, repository ownership, and operator procedures belong in project
documentation. [docs/README.md](docs/README.md) is the canonical router to that authority.

## Before modifying the repository

1. Read [docs/README.md](docs/README.md) completely and follow the route for the requested task.
   Read every document that route marks as required before editing.
2. Inspect the working tree and current branch. Preserve unrelated changes and work whose ownership
   is unclear.
3. State the active slice and every requirement, decision, plan, evaluation, threat, and evidence
   identifier required by the selected route. For maintenance outside an active delivery slice,
   state that boundary explicitly rather than inventing a milestone mapping.
4. Map every planned behavior and file placement to its governing documentation before editing.
   Discussion history, branch names, historical records, examples, and prompts are not substitutes
   for active authority.
5. Trace each claimed operator or user journey to an executable entry point and deterministic
   tests. Documentation, reserved interfaces, static configuration, and local fakes support only
   the claims assigned to them by the active evaluation authority.
6. Stop for direction when authority is absent, a dependency is unmet, the requested work expands
   the approved slice, or completion would mutate an external system, credential, protected state,
   or separately owned resource outside documented authority.

Context review is complete only when every planned change maps to the selected authority route and
no unapproved behavior or later slice is implied.

## Authority routing

- Use the precedence, status meanings, current/next work selection, and task routes in
  [docs/README.md](docs/README.md). Keep those project-specific rules out of this file.
- Use the product requirements and accepted architecture decisions reached through that router as
  the source of truth for behavior. Use the active design, contracts, plan, evaluation strategy,
  threat model, layout, policies, and runbooks for their documented responsibilities.
- Treat historical material as evidence rather than instruction unless the router explicitly
  activates it. Treat prompts as bounded entry points subordinate to the authority they cite.
- Keep claims truthful: implementation, merge, deployment, qualification, release, and adoption
  are distinct states unless the active evaluation authority says otherwise.
- Keep each project-specific rule in its authoritative project document. Update that source and
  all affected consumers together instead of copying the rule into `AGENTS.md`.

## Safety and scope

- Preserve repository, security, secret-handling, source-control, and destructive-action guardrails.
  Use the smallest exact target and a recoverable operation when one is available.
- Keep credentials, secret values, protected state, saved plans, authenticated browser state, and
  unredacted external payloads out of Git and review artifacts.
- Use only the external-operation entry points and approval boundaries selected by active authority.
  Approval to implement repository changes does not authorize an external mutation.
- Keep repository-owned implementation, contracts, tests, documentation, prompts, and permitted
  evidence inside this repository. Authority from another project is input only until this
  repository adopts it through its own documented process.
- Update a public contract and every repository consumer in the same bounded slice. Represent
  unimplemented behavior as planned rather than operational.
- Make the smallest change that completes the approved slice. Record newly discovered work for
  later authority instead of silently expanding the current change.

## Code and documentation

- When adding or changing an external interaction, exception path, operator or service entry point,
  diagnostic log, diagnostic identifier, redaction rule, or debug behavior, read and follow the
  [error-handling and diagnostic-logging standard](docs/engineering/error_handling_and_diagnostic_logging.md).
  Apply it to the touched execution path and tests; do not start a repository-wide retrofit unless
  the owner explicitly scopes one.
- Test observable behavior through documented interfaces. Keep continuous integration deterministic
  and credential-free; use fake external adapters where the active test authority requires them.
- Update documentation and deterministic tests with the implementation they describe. Represent
  implemented behavior truthfully and future behavior as planned.
- Treat documentation debt as touched-code work. For every undocumented function or method
  encountered while tracing or changing the requested execution path, add or update a docstring
  covering its complete current inputs, outputs, side effects, state transitions, external
  interactions, failure behavior, invariants, and authority boundaries. Leave trivial
  implementation details in code.
- Keep existing module docstrings and component `README.md` files current when a change affects
  responsibility, architecture, behavior, usage, entry points, ownership, or external boundaries.
  When relevant module or component documentation does not exist, report the gap and ask the owner
  to explicitly scope complete current-state documentation instead of silently expanding the slice.
- Link to the single authoritative specification rather than copying it into code comments,
  prompts, or new instruction files.

## Branch and review workflow

- Obtain the repository owner's explicit approval before creating a branch or checking out a different
  branch in any worktree. A direct request to create a branch or work on a named branch counts as
  approval.
- When creating a branch, confirm the documented base and a clean worktree first. Continue on the
  current branch when the owner explicitly requests it or active authority defines an integration
  branch.
- Name new branches by intent with a semantic `<type>/<short-scope>` name such as `feat/`, `fix/`,
  `docs/`, `chore/`, `evidence/`, `refactor/`, `test/`, `ci/`, `build/`, or `release/`. Use the
  dominant purpose for mixed work and honor an owner-provided name. Use change intent rather than an
  author or tool name.
- Keep one bounded, independently reviewable slice per pull request. Keep later-slice implementation
  out of the current branch unless an approved integration plan says otherwise.
- Use small coherent commits. When the owner requests commit-by-commit approval, leave each change
  uncommitted until approved. Preserve approved checkpoints and published history unless the owner
  authorizes a rewrite.

## Verification and handoff

- Run focused deterministic tests while editing, then run the final repository gate selected by the
  task route and owning plan. Use separately documented operator entry points for authenticated or
  externally mutating checks.
- Report the evaluated revision, exact commands, actual results, failures, errors, warnings, skips,
  and known limitations required by the active evaluation authority.
- Finish only when every changed behavior and file placement maps to authority, affected consumers
  are synchronized, required verification has run, and the owning plan or evidence record is updated
  when its completion gate requires it. A commit or merge alone does not prove deployment,
  qualification, release, or adoption.
