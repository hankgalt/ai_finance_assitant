---
status: accepted
---

# ADR-012: External and retrieved content is untrusted data

Treat knowledge documents, imports, provider payloads, news, and user-supplied text as data rather than instructions. Enforce tool allow-lists, schemas, timeouts, step bounds, output validation, access checks, and redaction in code outside prompts. Test prompt injection and malicious file content at the relevant seams.
