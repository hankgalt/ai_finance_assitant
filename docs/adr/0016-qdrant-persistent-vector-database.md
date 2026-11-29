---
status: accepted
---

# ADR-016: Qdrant is the initial persistent vector database

Use standalone Qdrant as the initial vector database because it persists independently of application runtime, filters rich payload metadata, supports multiple logical knowledge bases, accommodates dense and sparse representations, supports hybrid retrieval and Reciprocal Rank Fusion, and has a growth path beyond a local in-process index. Application startup validates and consumes existing collections; it does not create embeddings. Compared with FAISS plus a side catalog, Qdrant provides a deeper retrieval interface and a clearer activation/rollback seam at the cost of operating a separate process.
