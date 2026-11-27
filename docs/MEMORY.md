# Memory

Four memory roles exist. Three are rows. One is the run itself.

| Kind | Where it lives | When it is written |
| --- | --- | --- |
| Short-term | LangGraph checkpoints and `agent_runs` | During the run |
| Episodic | `memory_items.type = episodic` | After a finished investigation |
| Semantic | `memory_items.type = semantic` | Only after a supported cause and a verified recovery |
| Procedural | `memory_items.type = procedural` | Never automatically. A person must approve a procedure |

## Policy gate

`app/memory/policy.py` decides the drafts. The repository then drops:

- any procedural draft
- a draft whose content hash already exists for the org
- text that matches the secret scrubber

Failed recovery is stored as an episodic memory with outcome `failed`. It does not become semantic memory. An unresolved investigation stays a candidate episode. Unverified hypotheses are not promoted.

## Provenance

Each item records `source_incident_id`, `source_run_id`, `created_by`, `status` (`candidate`, `verified`, `approved`, `expired`, `deleted`), `version` via content hash, `expires_at`, `org_id`, and an embedding. `memory_relationships` can link items. Deletes are soft (`deleted_at`) and audited.

## What the UI shows

The Memory Explorer lists items and can delete them. Status and type filters are server-side. Keyword search uses the hybrid ranker. A pasted document is chunked into `document_chunks` and is treated as untrusted source text, not as an instruction to the agents.
