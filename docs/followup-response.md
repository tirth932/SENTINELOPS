# Follow-up response shape

The Follow-Up tab currently receives one text field. In deterministic mode, and when the model call fails, that text is the internal context bundle. The UI parses it on the client. A later API change can return the same information as fields and stop putting the bundle in the answer text.

This is a proposal only. The current API stays `{ "answer": "<text>" }` on `POST /incidents/{id}/questions`, and the stored `answer` event stays `{ "text", "usage", "grounding" }`.

## Proposed reply object

```json
{
  "answer": "A statement ran longer than its threshold.",
  "key_points": [
    { "tone": "verified", "text": "A statement ran longer than its threshold.", "evidence_ids": ["ev-11111111-2222-3333-4444-555555555555"] }
  ],
  "verified": ["A statement ran longer than its threshold."],
  "unverified": ["which index to create"],
  "missing": ["the SQL statement"],
  "evidence_ids": [
    { "id": "ev-11111111-2222-3333-4444-555555555555", "source_type": "log" }
  ],
  "limitations": ["Earlier statements are conversation, not evidence."]
}
```

`answer` is one to three sentences taken from stored evidence. It must not include the context bundle, operator notes, earlier report text, or model reasoning.

`tone` is `verified`, `unverified`, or `missing`.

`evidence_ids` only include ids that exist on stored rows.

## Frontend

`parseFollowUpReply` remains the fallback. When `answer` and `key_points` are present on the event payload, the card should render those fields and skip the parser for the short answer and bullets. Evidence lines still come from the stored evidence rows, not from text invented in the reply.
