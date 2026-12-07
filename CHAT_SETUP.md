# Chatbot implementation and local setup

## What is implemented

- `POST /chat` validates a 1-4000 character message and requires a `company_id`.
- Chat history is kept in a module-level, lock-protected in-memory store, scoped by `(company_id, session_id)`, with a configurable turn and session limit.
- Follow-up questions are rewritten by Gemini only when prior history exists.
- Chroma retrieval always applies `company_id` as a metadata filter and applies a configurable relevance threshold.
- Gemini returns structured `{answer, grounded, cited_indices}` output. Only cited chunks are returned as deduplicated sources.
- Unanswered requests return a polite fallback with an empty `sources` list.
- Router background tasks retain the existing CLUSTERING embedding and SQLite question logging flow.
- The frontend sends a temporary demo tenant ID for chat and indexing operations.

## Configuration

Backend: copy `rag-chatbot/backend/.env.local.example` to `.env.local`, then set a valid `GEMINI_API_KEY`. Do not commit `.env.local`.

Relevant backend settings:

- `CHAT_TOP_K=5`
- `CHAT_MIN_RELEVANCE_SCORE=0.35`
- `CHAT_MAX_HISTORY_TURNS=6`
- `CHAT_MAX_SESSIONS=1000`

Frontend: `NEXT_PUBLIC_COMPANY_ID=demo-company` can be set in `rag-chatbot/frontend/.env.local`. The default is `demo-company`.

The frontend and backend tenant IDs must match. Re-index documents after setting a tenant ID so each Chroma chunk has `company_id` metadata.

## Important security and deployment limitations

Authentication has not yet been implemented in this repository. `company_id` is currently supplied by the client as a temporary development/demo tenant selector. This is **not production-safe tenant authorization**: a user can change the ID in a request. Before deployment, derive the company ID from a verified login/JWT/session on the backend and do not accept a client-selected company ID as authority. Apply that trusted identity to chat, upload, list, status, delete, clear-index, and analytics endpoints.

Session history is process-local memory. It is lost on restart and is not shared between multiple workers/instances. Use a shared store such as Redis or a database before running multiple workers or requiring durable conversations.

The existing analytics database/reporting is not yet tenant-scoped. Do not expose cross-company analytics to company admins until authentication and company-level analytics filtering are implemented.

The chat path is Python-compiled, but live Gemini/Chroma integration tests require a configured API key, dependencies, and an indexed tenant collection.
