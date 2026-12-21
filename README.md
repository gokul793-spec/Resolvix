# Resolvix
AI powered customer support and complaint resolution agent

## Agentic AI and RAG module

The asynchronous `process_complaint(customer_id, conversation_id, message)` entry point
is available from `app.agentic_ai`. It returns a Pydantic-validated `ComplaintResult`
with the customer reply, classification, confidence, ticket/escalation recommendations,
and policy sources. It recommends tickets only; it does not create them or perform
backend actions.

### Setup

Install the Python dependencies from `requirements.txt` and set `GEMINI_API_KEY` in the
environment. `GEMINI_MODEL` optionally selects a Gemini model (default:
`gemini-2.5-flash`). Put UTF-8 `.txt` policy documents in `app/knowledge_base/`; a
nested folder name or, for a root-level file, its filename stem is used as the category.
No example policy content is included.

On first retrieval, documents are chunked and embedded with
`sentence-transformers/all-MiniLM-L6-v2`. ChromaDB persists the index under
`app/chroma_db/` by default. `RESOLVIX_CHROMA_PATH` changes that location and
`RESOLVIX_RAG_MAX_DISTANCE` configures the cosine-distance relevance cutoff
(default `0.55`).

If no relevant policy is retrieved, or a proposed answer fails evaluation, the module
does not provide an unsupported policy answer and recommends human follow-up. Generated
responses are explicitly prohibited from claiming an unconfirmed refund, replacement,
or other backend action as completed.
