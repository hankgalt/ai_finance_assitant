---
status: superseded by ADR-016
---

# ADR-004: FAISS local vector retrieval plus metadata catalog

The earlier plan combined FAISS with SQLite/JSON metadata because a coursework milestone named
FAISS. It is not the product baseline: persistence, metadata filtering, collection activation, and
hybrid retrieval would be split across shallow interfaces. The completed substitution evidence is
preserved in the [historical M9 coursework
baseline](../evidence/m9/coursework-acceptance-baseline.md).
