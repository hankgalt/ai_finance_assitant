# Design proposals

This directory contains sequenced, bounded design proposals for repository work that needs more
implementation detail than the authoritative system-design summary should carry. A proposal is
subordinate to accepted requirements and ADRs. It does not establish implemented behavior,
completion evidence, operator authority, or permission to mutate an external system.

The authoritative system design links a proposal when it is the current implementation reference.
The owning milestone plan remains authoritative for sequencing and exit gates. When implementation
settles a proposed interface, update the proposal status and every authoritative consumer together.

Three-digit filename prefixes provide stable presentation order within this directory. They do not
define execution order or become machine identifiers.

## Index

| Sequence | Status | Proposal | Scope |
|---:|---|---|---|
| 000 | Proposed — not implemented | [M12-W5 operational-contract module design](000_M12_W5_operational_contract_module_design.md) | Closed Finance-owned state graph, semantic transitions, reconciliation/readback adapters, recovery and concurrency rules, legacy compatibility, and phased M12-W5 implementation plan |
