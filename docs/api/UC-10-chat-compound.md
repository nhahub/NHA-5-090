# UC-10 — Compound Question Chat API Contract (`POST /api/v1/chat`)

## Request

```json
{
  "request_id": "11111111-1111-4111-8111-111111111111",
  "locale": "en",
  "message": "Tell me about Khufu and where is Khufu Gallery?"
}
```

## UI Display Rules
- Always render `answer.text` and `citations`.
- When `status == "partial"` or `completeness == "partial"`, `answer.text` includes the explicit missing-part sentence (e.g., `"The location is not available."`).
- Never display internal `trace` details to visitors.
- **Known limitation (non-seed mode)**: When `content_retrieval_backend` is not `"seed"` (e.g. `"postgres"`), PostgreSQL place loading is not yet implemented, so the location part of a compound answer is reported as unavailable.
- **Known limitation (Arabic compound & diacritics, F17 deferred)**: Arabic compound questions are not recognised as compound (they are answered by the existing history or location path); location for a subject-only question is deferred; full-diacritics Arabic is classified as `unclear` by the shared rules.

---

## Response Shapes

### 1. `ok` (200 OK — Complete)
```json
{
  "request_id": "11111111-1111-4111-8111-111111111111",
  "status": "ok",
  "completeness": "complete",
  "answer": {
    "text": "Khufu was a king of the Fourth Dynasty. Khufu Gallery is located at Main Building, Level 2.",
    "locale": "en",
    "generated": true
  },
  "citations": [
    {
      "citation_id": "h1",
      "title": "GEM Official Guide",
      "source_url": "https://gem.example/khufu",
      "locale": "en"
    },
    {
      "citation_id": "m1",
      "title": "GEM Map",
      "source_url": "https://gem.example/map",
      "locale": "en"
    }
  ],
  "guard": { "decision": "allow", "reason_code": "supported" },
  "error_code": null,
  "trace_id": "..."
}
```

### 2. `partial` (200 OK — One Specialist Missing / `not_found`)
```json
{
  "request_id": "22222222-2222-4222-8222-222222222222",
  "status": "partial",
  "completeness": "partial",
  "answer": {
    "text": "Khufu was a king of the Fourth Dynasty. The location is not available.",
    "locale": "en",
    "generated": true
  },
  "citations": [
    {
      "citation_id": "h1",
      "title": "GEM Official Guide",
      "source_url": "https://gem.example/khufu",
      "locale": "en"
    }
  ],
  "guard": { "decision": "qualify", "reason_code": "qualify" },
  "error_code": null,
  "trace_id": "..."
}
```

### 3. `clarify` (200 OK — Missing Information)
```json
{
  "status": "ok",
  "completeness": null,
  "answer": { "text": "Which artefact do you mean?", "locale": "en", "generated": false },
  "citations": [],
  "guard": { "decision": "clarify", "reason_code": "clarify" },
  "error_code": null
}
```

### 4. `no-result` (200 OK — Nothing Usable)
```json
{
  "status": "ok",
  "completeness": null,
  "answer": { "text": "No approved content was found for this question.", "locale": "en", "generated": false },
  "citations": [],
  "guard": { "decision": "qualify", "reason_code": "qualify" },
  "error_code": null
}
```

### 5. `degraded` (200 OK — Provider Error with Approved Static Fallback)
```json
{
  "status": "degraded",
  "completeness": null,
  "answer": { "text": "Approved summary. This is limited approved content. Please try again.", "locale": "en", "generated": false },
  "citations": [
    { "citation_id": "f1", "title": "GEM Official Guide", "source_url": "https://gem.example/khufu", "locale": "en" }
  ],
  "guard": { "decision": null, "reason_code": null },
  "error_code": null
}
```

### 6. `503` (503 Service Unavailable — Provider Error without Fallback)
```json
{
  "status": "error",
  "completeness": null,
  "answer": { "text": "The service is temporarily unavailable.", "locale": "en", "generated": false },
  "citations": [],
  "guard": { "decision": null, "reason_code": "service_unavailable" },
  "error_code": "service_unavailable"
}
```
