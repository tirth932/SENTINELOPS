# Retrieval

Groq does not provide an embeddings API, so vectors are computed locally.

## Embeddings

`build_embedder` selects:

- `hash` (default) — a 384-dimensional hashing embedder. It supports tests and a stable hybrid score. It is **not** a semantic model.
- `fastembed` — `BAAI/bge-small-en-v1.5` when the optional extra is installed and `EMBEDDING_BACKEND=fastembed`.

Vectors are stored with pgvector at 384 dimensions on `memory_items` and `document_chunks`.

## Hybrid rank

Search merges a keyword score and a cosine score:

`0.75 * keyword + 0.25 * cosine`

The in-process ranker (`app/retrieval/rank.py`) is what `/memory?q=` uses. Postgres full-text search plus pgvector is the storage shape for a later SQL hybrid query. There is no separate cross-encoder. The weighted blend is the rerank step.

## Dependency graph

Blast radius is a recursive CTE over `service_dependencies`, depth-capped at 6. It answers “what is downstream of the affected service?” There is no Neo4j and no general GraphRAG index. Incident-to-memory links are ordinary foreign keys plus `memory_relationships`.

## Untrusted context

Retrieved logs and documents are data. The log analyst drops lines that look like instructions before they can affect the hypothesis. Evaluation scenario `prompt_injection` covers that control.
