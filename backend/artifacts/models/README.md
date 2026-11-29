# Model adapter evidence

- `model-prompt-inventory.v1.json` records the selected adapters, model, prompt version, response
  schema, reasoning policy, and request limits without including prompts or credentials.
- `backend/artifacts/quality/model-adapter-test-results.json` records exact offline and live commands and their actual outcomes.

The authoritative selection rationale is
`docs/research/models/openai_model_selection.md`; delivery history and limitations are in
`docs/plans/006_M4_1_production_llm_adapter_and_live_model_qualification.md`.
