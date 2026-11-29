# Known limitations

These are properties of this build, not future wishes.

- **A real investigation can run without a Groq key when files are attached.** Parsing, timelines, hypotheses, and citations are deterministic. Groq is optional narration and image reading. With no file and no key, the run still stops as `model_mode=unconfigured` and does not invent telemetry.
- **Connectors are not live.** Every connector reports `not_configured`. A test call does not mark one as connected.
- **Real remediation does not touch customer infrastructure.** Recommendations stay `executable: false`. Restart, rollback, cache clear, and config change still run only on sandbox incidents, and only after approval.
- **Sandbox telemetry is simulated.** Those rows are labelled. Logs, metrics, traces, deploys, and health for a sandbox incident come from scenario worlds.
- **Hash embeddings by default.** They make hybrid ranking deterministic. They do not retrieve by meaning. Install the `embeddings` extra and set `EMBEDDING_BACKEND=fastembed` for bge-small. The investigation ranks evidence inside the incident with that same keyword overlap. It is not semantic search, and it does not add a vector index.
- **Naive timestamps are not treated as UTC.** A timestamp without a zone stays off the ordered timeline. Timezone-aware timestamps are normalized to UTC and the original text is kept. Clock disagreements are reported and are not rewritten.
- **Stored events are a capped selection.** A file is examined up to 100,000 lines and at most 2,000 significant events are stored. Lines past 100,000 stay unexamined. The parent row records source lines, lines examined, lines not examined, and `processing_status` of `complete` or `partial`. Partial means those lines were not read. It does not mean the 2,000-event cap dropped a line, and it does not change the investigation decision. The original upload remains the attachment. Uploads stay capped at 10 MB.
- **Incident create, upload, and investigate are rate limited.** The default is 60 requests per minute per organization. One Redis script increments the counter and sets the window only when the key has no expiry, so the count and the expiry are one atomic operation. Without Redis, or when a Redis call fails, that request is still counted on a process-local window. Those counts are not shared across processes. Expired in-memory keys are dropped. A limited response includes `Retry-After` and does not retry by itself. Upload size, DOCX entry count, and uncompressed size stay capped as well.
- **Failure chains are only built from cited signal pairs.** Both ends must be stored evidence, and the earlier timestamp must include a timezone. A gap is temporal. An edge is not marked established from order alone. A loop in the cited calls is rejected instead of confirmed. Redis, disk, packet loss, and CPU stay their own causes unless an earlier cited dependency explains them.
- **A long file keeps a spread of evidence.** When more than 2,000 significant lines exist, a repeated message is stored at most twice, the first and last lines are kept, and one strong line is kept from each part of the file. The rest of the cap is filled by that same score, then by line number. Each stored line records why it was kept. The parent row records how many significant lines were examined, stored, and omitted. This is a count, not a quality score. The original upload remains the attachment.
- **An investigation fingerprint hashes stored rows, the rules version, the parser version, the selection version, and the scan and duplicate caps.** It does not hash the written summary, the support label, or the leading category. The same rows produce the same fingerprint. A previous report with no fingerprint is compared as unavailable. Nothing is invented for it. The previous report is not rewritten.
- **Scanned PDFs are not OCR'd.** A PDF with no text layer is reported as unreadable. Images are read only when a vision model is configured, and an image is not a root cause.
- **Evaluation runs in the API process.** `POST /evaluations/runs` executes the 12 deterministic sandbox scenarios inline. The file-based investigations are pytest fixtures, not the in-app lab. Incident investigations are still queued on the worker.
- **In-flight checkpoints from before the evidence engine should be restarted.** New graph fields are optional on read, but a paused run will not grow the new timeline by itself.
- **Two simulator processes.** The worker mutates its own memory and records `sim_mutations`. The API reads the pristine world and overlays "recovered" when a mutation says so. Health after recovery is coarse: affected services are marked healthy rather than re-simulated sample by sample.
- **SSE polls Postgres.** Redis pub/sub is published by the worker, but the HTTP stream tails `incident_events` every 0.8 seconds and stops after 600 ticks.
- **Deterministic provider is not an LLM.** It is a rules narrator. Do not describe a deterministic run as a Groq completion.
- **Groq can plan real investigations when a key is set.** The evidence engine still decides facts, numbers, and citations. Sandbox routing stays on the rules planner.
- **Procedures are not auto-written.** That is a policy, not a bug.
- **A2A is a design boundary only.**
- **No Neo4j.** Blast radius is a SQL recursive query.
- **Local database password** `sentinel` is for Compose. It is not a production secret. `APP_ENV=production` refuses a URL that still uses it.
- **Uploads are a host directory, not object storage.** Compose bind-mounts `./backend/var/uploads`. That survives an API container restart. An ephemeral container filesystem does not.
- **Postgres backups are a second Compose volume.** `pgbackups` is not `pgdata`, and it is still the same host unless `BACKUP_DIR` is mounted elsewhere. Redis is not backed up and has no volume in Compose.
- **`0002` downgrade is not a full reverse.** It drops tables added in that revision and does not undo the column changes. Tested downgrades are `0005` to `0004` and `0004` to `0003`.
- **The API image installs dev tools and runs as root.** Compose runs pytest in that image.
- **Nothing deploys to production by itself.** The release workflow only builds an image.
- **MCP approval check** looks for `approval_requests.status = 'approve'` (the decision string).
- **Playwright visual snapshots** are not stored in git. Overflow and role-based checks are.
