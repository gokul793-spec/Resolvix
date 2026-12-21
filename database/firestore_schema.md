# Resolvix Firestore Schema

## users
Document ID: Firebase UID
- uid, name, email, role (`customer`, `support_agent`, `admin`)
- created_at, updated_at

## products
- name, description, category, price, image_url, stock, active
- created_at, updated_at

## orders
Document ID: order ID
- order_id, customer_id (Firebase UID), status
- tracking_number, estimated_delivery, updated_at

The backend exposes only these read-only fields to the AI after verifying that
`customer_id` matches the authenticated customer. No live order records are currently
seeded; the assistant must not infer order status when a record is absent.

## conversations
- conversation_id, customer_id, status, created_at, updated_at

## messages
- message_id, conversation_id, customer_id, sender, message, timestamp
- intent, category, priority, confidence, sources
- issue_summary, requested_outcome, clarification_needed, clarification_question
- source_details, order_lookup_status, escalation_reasons, agent_activity

## message_feedback
Document ID: assistant message ID
- message_id, conversation_id, customer_id, rating (`helpful`, `not_helpful`)
- created_at, updated_at

## tickets
- ticket_id, customer_id, conversation_id, subject, description
- category, priority, status, assigned_to, ai_summary
- created_at, updated_at, resolved_at

## ticket_notes
- note_id, ticket_id, staff_id, note, created_at

## ai_settings
Document ID: `global`
- policy_answering_enabled, resolution_suggestions_enabled
- automatic_ticket_creation_enabled, escalation_recommendations_enabled
- high_priority_ai_handling_enabled, updated_by, updated_at

## Seed products
Call `POST /api/products/seed` once against the running backend. It creates products only when the collection is empty.
