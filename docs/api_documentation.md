# Resolvix API

## Public
- `GET /health`
- `GET /api/products`
- `GET /api/products/categories`
- `GET /api/products/{product_id}`
- `POST /api/products/seed` (adds missing sample products without replacing existing products)

## Customer
Send `Authorization: Bearer <Firebase ID token>`.
- `POST /api/chat/conversations`
- `GET /api/chat/conversations`
- `GET /api/chat/conversations/{conversation_id}`
- `POST /api/chat/message`
- `POST /api/chat/conversations/{conversation_id}/messages/{message_id}/feedback`
- `POST /api/tickets`
- `GET /api/tickets/my`
- `GET /api/tickets/{ticket_id}`
- `GET /api/customers/me`
- `PATCH /api/customers/me`

`POST /api/chat/message` runs the integrated complaint workflow when `GEMINI_API_KEY`
is configured. Its structured response includes policy sources and a `consent_required`
flag when a ticket is recommended. Ticket creation remains a separate explicit,
authenticated `POST /api/tickets` request. The workflow receives up to ten recent,
customer-owned messages for context. It may read an order only when the authenticated
customer owns the matching `orders/{order_id}` document; it does not change order data.
No live order documents are currently seeded. Feedback accepts `helpful` or `not_helpful`
for an assistant message owned by the authenticated customer. The response and persisted
assistant message include a concise `agent_activity` list, an issue summary, requested
outcome when stated, and clarification status. Activity describes completed checks and
next steps; it does not expose private model reasoning. An order-specific request without
an order number returns `order_lookup_status: "identifier_required"` and asks for that
detail without recommending a ticket unless a separate escalation condition applies.

## Staff
- `GET /api/admin/me`
- `GET /api/admin/tickets`
- `PATCH /api/admin/tickets/{ticket_id}`
- `POST /api/admin/tickets/{ticket_id}/notes`
- `POST /api/admin/tickets/{ticket_id}/assign`
- `GET /api/admin/customers`
- `GET /api/admin/customers/{customer_id}`
- `GET /api/admin/dashboard/stats`
- `GET /api/admin/dashboard/activity`
- `GET /api/admin/dashboard/analytics`
- `GET /api/admin/ai/quality`
- `GET /api/admin/settings`
- `PATCH /api/admin/settings`

`GET /api/admin/ai/quality` returns aggregate response counts, latency, escalations,
policy-source coverage, and customer feedback counts without returning conversation text.
