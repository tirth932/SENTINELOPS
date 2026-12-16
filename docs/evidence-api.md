# Evidence library API

The Evidence Library reads `GET /api/v1/evidence`. That response has no query parameters. It returns the newest 100 records for the organization:

```json
{
  "items": [
    {
      "id": "ev-…",
      "incident_id": "…",
      "source_type": "log",
      "content": "first 500 characters",
      "simulated": false,
      "verification_status": "unverified"
    }
  ]
}
```

The page filters, sorts, dedupes, and pages those rows in the browser. Counts are computed from this list only. Citation counts, tool names, and run ids are not in the payload, so the library does not show them.

## Recommended query parameters

When the list grows past one page, the same route should accept:

| Param | Meaning |
| --- | --- |
| `limit` | Page size. |
| `cursor` | Opaque cursor from the previous page. |
| `kind` | `log`, `metric`, `trace`, `deploy`, `report`, `document`, or `note`. |
| `incident_id` | Only rows for one investigation. |
| `q` | Search in id and content. |
| `verified` | `true` or `false`. |

Until those exist, the library says it is showing the newest records the current endpoint returns.
