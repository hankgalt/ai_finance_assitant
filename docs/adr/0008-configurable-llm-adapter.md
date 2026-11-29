---
status: accepted
---

# ADR-008: Configurable LLM adapter and no mandatory fine-tuning

Place model invocation behind a structured LLM adapter, record the model/prompt version used for a Run, and test with deterministic fakes. Choose an economical current model through evaluation rather than hard-code historical course guidance. Fine-tuning requires measured benefit and is not an initial-release requirement.
