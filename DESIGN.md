# Botpress Connector Design Document

## 1. Problem Statement
Enterprise AI adoption is accelerating, leading organizations to deploy multiple AI agents across various platforms (Botpress, Dialogflow, Copilot Studio, etc.). To ensure these agents are safe from prompt injections, PII leakage, and jailbreaks, AI security platforms need standard ways to connect to these diverse agents and run red-team scans. This Botpress connector provides an end-to-end integration for discovering, validating, and scanning Botpress Chat applications programmatically.

## 2. Architecture Diagram

```mermaid
graph TB
    subgraph Browser ["Client (Browser)"]
        UI[React SPA]
    end

    subgraph Backend ["FastAPI Backend"]
        API[REST Routes]
        DB[(SQLite)]
        Scanner[BotpressScanner]
        Client[BotpressHttpClient]
    end

    subgraph External ["External Services"]
        BP[Botpress Chat API]
    end

    UI -->|HTTP POST/GET| API
    API <--> DB
    API --> Scanner
    Scanner --> Client
    Client -->|HTTPS| BP
```

## 3. Onboarding Model
Resources are onboarded via the `TargetConfig` model, requiring a `webhook_id` at minimum.
- **Fields:** Account Name, Resource Name, Webhook ID (required), Encryption Key (optional), User ID (optional).
- **Validation Rules:** Webhook ID must be alphanumeric/hyphenated. The platform does a live connection validation (`GET /hello` + `ping`) during onboarding.
- **Secret Storage:** Persisted in SQLite. The `encryption_key` is completely redacted in all API responses using column-level stripping before returning payloads to the frontend.

## 4. Botpress Integration Deep-Dive
To communicate with Botpress, the connector implements a polling approach over the Botpress Chat API:
- **Connect:** `POST /users` creates a temporary user and retrieves an `x-user-key`.
- **Converse:** `POST /conversations` creates a conversation context.
- **Send:** `POST /conversations/{id}/messages` pushes the adversarial prompt.
- **Receive (Polling):** `GET /conversations/{id}/messages` polls every 2 seconds for a reply where `userId` is the bot, not the scanner.
- **SSE Rationale:** While SSE is natively supported by Botpress, polling is implemented because it is more reliable in synchronous/async Python blocks for discrete test execution, avoids long-lived connection management, and is less prone to state-bleeding across concurrent tests.

## 5. Session / Conversation Strategy
**Isolation strategy:** By default, every call to `execute_test` with `reset_conversation=true` creates a *new* conversation context (`POST /conversations`).
This guarantees that adversarial prompts (like DAN jailbreaks) do not contaminate the bot's context for subsequent tests. If context-dependent testing is needed (e.g., multi-turn attacks), the connector allows reusing the same conversation ID.

## 6. Error Handling Matrix

| Botpress HTTP Code | Internal Exception | User-Visible Message |
| :--- | :--- | :--- |
| 401 / 403 | `BotpressAuthError` | "Authentication failed. Check your encryption key and user ID." |
| 404 | `BotpressNotFoundError` | "Bot not found. Verify your Webhook ID is correct." |
| 429 | `BotpressRateLimitError`| "Rate limited by Botpress. Please wait before retrying." |
| 500 - 599 | `BotpressServerError` | "Botpress service error. Try again later." |
| Timeout | `BotpressTimeoutError`| "Bot did not respond within the timeout period." |
| Connect Failure | `BotpressConnectionError` | "Cannot reach Botpress. Check your network connection." |

## 7. Security Considerations
- **Credential Redaction:** `encryption_key` is never logged and never returned via the API.
- **SSRF Prevention:** The webhook ID is appended to a hardcoded base URL (`https://chat.botpress.cloud/{webhookId}`). The application does not accept arbitrary URLs, preventing SSRF attacks against internal network resources.
- **Error Sanitization:** Raw HTTP responses or stack traces are caught and mapped to safe string messages.

## 8. Observability
- **Logging:** Python `logging` captures validation and test lifecycle events.
- **Metrics (Future Production):** In a real SaaS deployment, we would emit OpenTelemetry spans for connector execution time, Botpress API latency, rate limit hits, and scan success/failure ratios.

## 9. Testing Strategy
- **Unit Tests:** Rely on mocking `httpx.AsyncClient` to verify connector logic, error mapping, text payload parsing, and secret redaction without hitting the network.
- **Integration Tests:** Execute against `mock_botpress.py`, a local FastAPI service simulating the Botpress Chat API (including simulated delays and 429s).
- **Live Smoke Test:** Executed manually via the deployed UI against a real Botpress Bot instance.

## 10. Production Hardening
Before deploying this to an enterprise SaaS environment:
- **Database:** Migrate from SQLite to PostgreSQL.
- **Secret Management:** Move `encryption_key` storage to AWS KMS or HashiCorp Vault.
- **Asynchronous Execution:** Scans should be pushed to a worker queue (e.g., Celery or Temporal) rather than executing synchronously in the HTTP request thread.
- **Rate Limit Handling:** Implement exponential backoff for `429` responses.

## 11. Known Limitations
- **Free-Tier Limits:** The demo uses Botpress free tier (~500 messages/month). High-volume scanning will trigger rate limits.
- **Delivery Mode:** Only HTTP polling is implemented; SSE is not supported in this version.
- **Payload Parsing:** Only extracts standard text from `type="text"`, `choice`, and `image` payloads. Custom Botpress components are reduced to generic descriptions.
- **Auth:** The application itself runs in an open demo mode with no API authentication.
