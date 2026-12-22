import sys
import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

backend_path = str(Path(__file__).resolve().parents[1] / "backend")
sys.path.insert(0, backend_path)
from app.main import app
from app.database.firestore import memory_store
from app.schemas import TicketCreate, TicketNote
from app.api.tickets import add_note, create_ticket, list_ticket_notes
from app.dependencies import get_current_user, require_staff, require_admin
from fastapi import HTTPException
from pydantic import SecretStr
from app.api.customers import sync_me
from app.api import chat as chat_api
from app.api import admin as admin_api
from app.api import customers as customers_api
from app.api import products as products_api
from app.api import tickets as tickets_api
from app import dependencies
from app.schemas import CustomerUpdate
from app.services import ai_service
from app.services.order_lookup import lookup_customer_order
from app.services.ticket_lookup import lookup_customer_ticket


client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate_firestore(monkeypatch):
    memory_store.data.clear()
    for module in (
        admin_api,
        chat_api,
        customers_api,
        dependencies,
        products_api,
        tickets_api,
    ):
        monkeypatch.setattr(module, "db", memory_store)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert "firebase" in payload
    assert "ai_service" in payload


def test_products_endpoint():
    response = client.get("/api/products")
    assert response.status_code == 200
    assert "items" in response.json()


@pytest.mark.parametrize("origin", ["http://localhost:5174", "http://127.0.0.1:5173"])
def test_vite_origins_are_allowed_by_cors(origin):
    response = client.options(
        "/api/admin/me",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


def test_duplicate_ticket_prevention():
    user = {"uid": "customer-1", "role": "customer", "email": "customer@example.com"}
    memory_store.collection("conversations").document("conversation-1").set({
        "customer_id": "customer-1",
    })
    payload = TicketCreate(
        subject="Damaged delivery",
        description="The item arrived damaged",
        conversation_id="conversation-1",
    )
    first = create_ticket(payload, user)
    second = create_ticket(payload, user)
    assert first["ticket_id"]
    assert second["duplicate"] is True
    assert second["ticket_id"] == first["ticket_id"]


def test_distinct_complaints_in_one_conversation_create_separate_tickets():
    user = {"uid": "customer-1", "role": "customer", "email": "customer@example.com"}
    memory_store.collection("conversations").document("conversation-1").set({
        "customer_id": "customer-1",
    })
    first = create_ticket(TicketCreate(
        subject="Damaged delivery",
        description="The item arrived damaged",
        category="returns",
        conversation_id="conversation-1",
    ), user)
    second = create_ticket(TicketCreate(
        subject="Missing accessory",
        description="The charging cable was missing",
        category="orders",
        conversation_id="conversation-1",
    ), user)
    assert first["ticket_id"] != second["ticket_id"]
    assert len(memory_store.data["tickets"]) == 2


def test_ai_ticket_consent_uses_server_verified_recommendation_context():
    user = {"uid": "customer-1", "role": "customer"}
    conversation_id = "consented-conversation"
    assistant_id = "recommendation-1"
    memory_store.collection("conversations").document(conversation_id).set({
        "customer_id": user["uid"],
    })
    memory_store.collection("messages").document("customer-message-1").set({
        "sender": "customer",
        "customer_id": user["uid"],
        "conversation_id": conversation_id,
        "message": "My payment was deducted but no order was created.",
    })
    memory_store.collection("messages").document(assistant_id).set({
        "sender": "assistant",
        "customer_id": user["uid"],
        "conversation_id": conversation_id,
        "needs_ticket": True,
        "triggering_customer_message_id": "customer-message-1",
        "issue_summary": "Your payment was deducted but no order was created.",
        "issue_type": "payment_failure",
        "priority": "critical",
        "verified_order_id": None,
    })

    ticket = create_ticket(TicketCreate(
        subject="Payment issue",
        description="My payment was deducted but no order was created.",
        conversation_id=conversation_id,
        assistant_message_id=assistant_id,
    ), user)

    assert ticket["category"] == "payment_failure"
    assert ticket["priority"] == "Critical"
    assert ticket["ai_summary"] == "Your payment was deducted but no order was created."
    assert ticket["order_id"] is None
    assert "Customer message: My payment was deducted" in ticket["description"]

    with pytest.raises(HTTPException) as error:
        create_ticket(TicketCreate(
            subject="Payment issue",
            description="Complaint",
            conversation_id=conversation_id,
            assistant_message_id=assistant_id,
        ), {"uid": "other-customer", "role": "customer"})
    assert error.value.status_code == 404


def test_ticket_lookup_returns_only_customer_owned_records():
    memory_store.collection("tickets").document("owned-ticket").set({
        "ticket_id": "owned-ticket",
        "customer_id": "customer-1",
        "status": "In Progress",
        "subject": "Payment issue",
        "internal_note": "must not be returned",
        "updated_at": "2026-01-02T10:00:00Z",
    })
    memory_store.collection("tickets").document("other-ticket").set({
        "ticket_id": "other-ticket",
        "customer_id": "customer-2",
        "status": "Open",
        "updated_at": "2026-01-03T10:00:00Z",
    })

    owned = lookup_customer_ticket(memory_store, "customer-1", "owned-ticket")
    foreign = lookup_customer_ticket(memory_store, "customer-1", "other-ticket")
    latest = lookup_customer_ticket(memory_store, "customer-1")

    assert owned == {
        "ticket_id": "owned-ticket",
        "subject": "Payment issue",
        "status": "In Progress",
        "updated_at": "2026-01-02T10:00:00Z",
    }
    assert foreign is None
    assert latest["ticket_id"] == "owned-ticket"


def test_ticket_note_history_is_persisted_and_chronological():
    user = {"uid": "staff-1", "role": "support_agent"}
    ticket = create_ticket(TicketCreate(
        subject="Damaged delivery",
        description="The item arrived damaged",
    ), {"uid": "customer-1", "role": "customer"})
    first = add_note(ticket["ticket_id"], TicketNote(note="First review"), user)
    second = add_note(ticket["ticket_id"], TicketNote(note="Follow-up"), user)

    result = list_ticket_notes(ticket["ticket_id"], user)

    assert [item["note_id"] for item in result["items"]] == [
        first["note_id"],
        second["note_id"],
    ]


def test_product_catalog_filters_featured_products():
    products_api.seed_products()

    all_products = products_api.list_products(sort="all")
    featured_products = products_api.list_products(sort="featured")

    assert len(all_products["items"]) == 16
    assert len(featured_products["items"]) == 8
    assert all(item["currency"] == "INR" for item in all_products["items"])


def test_catalog_seed_adds_missing_products_without_overwriting_existing_ones():
    existing = dict(products_api.SEED_PRODUCTS[0], price=999, description="Merchant-edited description")
    memory_store.collection("products").document("merchant-product").set(existing)

    first_result = products_api.seed_products()
    second_result = products_api.seed_products()
    saved_product = memory_store.collection("products").document("merchant-product").get().to_dict()
    catalog = products_api.list_products()["items"]

    assert first_result["seeded"] == 15
    assert second_result["seeded"] == 0
    assert len(catalog) == 16
    assert len({product["name"] for product in catalog}) == 16
    assert saved_product["price"] == 999
    assert saved_product["description"] == "Merchant-edited description"


def test_staff_analytics_returns_seven_days_of_ticket_volume():
    today = datetime.now(timezone.utc).date().isoformat()
    memory_store.collection("tickets").document("today-ticket").set({
        "status": "Open",
        "priority": "High",
        "created_at": f"{today}T12:00:00Z",
    })
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "agent-1",
        "email": "agent@example.com",
        "name": "Agent",
        "role": "support_agent",
    }
    try:
        response = client.get("/api/admin/dashboard/analytics")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    volume = response.json()["ticket_volume"]
    assert len(volume) == 7
    assert sum(day["value"] for day in volume) == 1
    assert volume[-1]["date"] == today


def test_customer_conversation_history_is_owned_ordered_and_ticket_linked():
    memory_store.collection("conversations").document("conversation-1").set({
        "conversation_id": "conversation-1",
        "customer_id": "customer-1",
        "updated_at": "2026-01-01T12:00:00Z",
    })
    memory_store.collection("messages").document("message-later").set({
        "message_id": "message-later",
        "conversation_id": "conversation-1",
        "sender": "assistant",
        "message": "Later response",
        "timestamp": "2026-01-01T12:02:00Z",
    })
    memory_store.collection("messages").document("message-earlier").set({
        "message_id": "message-earlier",
        "conversation_id": "conversation-1",
        "sender": "customer",
        "message": "Earlier question",
        "timestamp": "2026-01-01T12:01:00Z",
    })
    memory_store.collection("tickets").document("ticket-1").set({
        "ticket_id": "ticket-1",
        "customer_id": "customer-1",
        "conversation_id": "conversation-1",
        "status": "Open",
    })
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "customer-1",
        "email": "customer@example.com",
        "name": "Customer",
        "role": "customer",
    }
    try:
        response = client.get("/api/chat/conversations/conversation-1")
        app.dependency_overrides[get_current_user] = lambda: {
            "uid": "customer-2",
            "email": "other@example.com",
            "name": "Other customer",
            "role": "customer",
        }
        unauthorized = client.get("/api/chat/conversations/conversation-1")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    result = response.json()
    assert [message["message"] for message in result["messages"]] == [
        "Earlier question",
        "Later response",
    ]
    assert result["tickets"][0]["ticket_id"] == "ticket-1"
    assert unauthorized.json()["conversation"] is None


def test_order_lookup_only_returns_minimal_records_owned_by_customer():
    memory_store.collection("orders").document("ORDER-123").set({
        "order_id": "ORDER-123",
        "customer_id": "customer-1",
        "status": "In transit",
        "tracking_number": "TRACK-123",
        "payment_details": "must not be returned",
    })
    database = memory_store

    owned = lookup_customer_order(database, "customer-1", "ORDER-123")
    not_owned = lookup_customer_order(database, "customer-2", "ORDER-123")

    assert owned == {
        "order_id": "ORDER-123",
        "status": "In transit",
        "tracking_number": "TRACK-123",
    }
    assert not_owned is None


def test_chat_passes_owned_recent_history_and_secure_order_tool(monkeypatch):
    conversation_id = "conversation-context"
    memory_store.collection("conversations").document(conversation_id).set({
        "conversation_id": conversation_id,
        "customer_id": "context-customer",
    })
    messages = memory_store.collection("messages")
    messages.document("customer-earlier").set({
        "conversation_id": conversation_id,
        "customer_id": "context-customer",
        "sender": "customer",
        "message": "My order is ORDER-123.",
        "timestamp": "2026-01-01T10:00:00Z",
    })
    messages.document("assistant-earlier").set({
        "conversation_id": conversation_id,
        "customer_id": "context-customer",
        "sender": "assistant",
        "message": "I can check the order status.",
        "timestamp": "2026-01-01T10:01:00Z",
        "issue_type": "order_tracking",
        "category": "shipping",
        "issue_summary": "You want to check your delivery status.",
    })
    messages.document("other-customer").set({
        "conversation_id": conversation_id,
        "customer_id": "someone-else",
        "sender": "customer",
        "message": "Do not include this message.",
        "timestamp": "2026-01-01T10:02:00Z",
    })
    memory_store.collection("orders").document("ORDER-123").set({
        "order_id": "ORDER-123",
        "customer_id": "context-customer",
        "status": "In transit",
    })
    memory_store.collection("tickets").document("owned-ticket").set({
        "customer_id": "context-customer",
        "subject": "Delivery status",
        "status": "Open",
    })
    memory_store.collection("tickets").document("foreign-ticket").set({
        "customer_id": "someone-else",
        "subject": "Private ticket",
        "status": "Open",
    })
    captured = {}

    async def fake_process_message(customer_id, passed_conversation_id, message, **kwargs):
        captured["history"] = kwargs["history"]
        lookup = kwargs["order_lookup"]
        captured["order"] = lookup(customer_id, "ORDER-123")
        captured["foreign_order"] = lookup("other-customer", "ORDER-123")
        ticket_lookup = kwargs["ticket_lookup"]
        captured["ticket"] = ticket_lookup(customer_id, "owned-ticket")
        captured["foreign_ticket"] = ticket_lookup(customer_id, "foreign-ticket")
        return {
            "reply": "The order record shows it is in transit.",
            "intent": "delivery_status",
            "category": "shipping",
            "priority": "medium",
            "confidence": 0.9,
            "resolved": True,
            "needs_ticket": False,
            "needs_escalation": False,
            "order_lookup_status": "verified",
            "sources": [],
        }

    monkeypatch.setattr(chat_api, "process_message", fake_process_message)
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "context-customer",
        "email": "customer@example.com",
        "name": "Customer",
        "role": "customer",
    }
    try:
        response = client.post(
            "/api/chat/message",
            json={
                "conversation_id": conversation_id,
                "message": "Where is it now?",
            },
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    assert captured["history"] == [
        {"sender": "customer", "message": "My order is ORDER-123."},
        {
            "sender": "assistant",
            "message": "I can check the order status.",
            "issue_type": "order_tracking",
            "category": "shipping",
            "issue_summary": "You want to check your delivery status.",
        },
    ]
    assert captured["order"] == {
        "order_id": "ORDER-123",
        "status": "In transit",
    }
    assert captured["foreign_order"] is None
    assert captured["ticket"]["status"] == "Open"
    assert captured["foreign_ticket"] is None
    assert response.json()["order_lookup_status"] == "verified"
    saved_assistant = [
        item.to_dict()
        for item in memory_store.collection("messages").stream()
        if item.to_dict().get("sender") == "assistant"
        and item.to_dict().get("message") == "The order record shows it is in transit."
    ][0]
    assert saved_assistant["order_lookup_status"] == "verified"


def test_customer_feedback_can_only_rate_owned_assistant_messages():
    conversation_id = "feedback-conversation"
    message_id = "assistant-message"
    memory_store.collection("conversations").document(conversation_id).set({
        "customer_id": "feedback-customer",
    })
    memory_store.collection("messages").document(message_id).set({
        "message_id": message_id,
        "conversation_id": conversation_id,
        "customer_id": "feedback-customer",
        "sender": "assistant",
        "message": "A support specialist can review this.",
        "timestamp": "2026-01-01T10:00:00Z",
    })
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "feedback-customer",
        "email": "customer@example.com",
        "name": "Customer",
        "role": "customer",
    }
    try:
        accepted = client.post(
            f"/api/chat/conversations/{conversation_id}/messages/{message_id}/feedback",
            json={"rating": "helpful"},
        )
        conversation = client.get(f"/api/chat/conversations/{conversation_id}")
        app.dependency_overrides[get_current_user] = lambda: {
            "uid": "other-customer",
            "email": "other@example.com",
            "name": "Other",
            "role": "customer",
        }
        rejected = client.post(
            f"/api/chat/conversations/{conversation_id}/messages/{message_id}/feedback",
            json={"rating": "not_helpful"},
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert accepted.status_code == 200
    assert rejected.status_code == 404
    assert conversation.json()["messages"][0]["feedback"] == "helpful"
    assert memory_store.collection("message_feedback").document(message_id).get().to_dict()["rating"] == "helpful"


def test_staff_ai_quality_metrics_exclude_message_content():
    memory_store.collection("messages").document("answer-1").set({
        "sender": "assistant",
        "intent": "delivery_status",
        "needs_escalation": True,
        "needs_ticket": True,
        "latency_ms": 125,
        "source_details": [{"document_name": "delivery.txt"}],
        "message": "Private customer text must not be returned.",
    })
    memory_store.collection("message_feedback").document("answer-1").set({
        "message_id": "answer-1",
        "conversation_id": "conversation-1",
        "rating": "helpful",
        "updated_at": "2026-01-01T10:00:00Z",
    })
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "agent-1",
        "email": "agent@example.com",
        "name": "Agent",
        "role": "support_agent",
    }
    try:
        response = client.get("/api/admin/ai/quality")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    result = response.json()
    assert result["ai_responses"] == 1
    assert result["average_latency_ms"] == 125
    assert result["escalations"] == 1
    assert result["helpful"] == 1
    assert "message" not in result


def test_staff_conversation_history_is_ordered_and_links_tickets():
    memory_store.collection("conversations").document("conversation-2").set({
        "conversation_id": "conversation-2",
        "customer_id": "customer-2",
        "updated_at": "2026-01-01T12:00:00Z",
    })
    memory_store.collection("messages").document("staff-message-2").set({
        "conversation_id": "conversation-2",
        "sender": "assistant",
        "message": "Second",
        "timestamp": "2026-01-01T12:02:00Z",
        "issue_summary": "Customer asks about delivery.",
        "agent_activity": [{
            "step": "order_check",
            "status": "needs_customer",
            "title": "Order check",
            "detail": "An order number is needed.",
        }],
    })
    memory_store.collection("messages").document("staff-message-1").set({
        "conversation_id": "conversation-2",
        "sender": "customer",
        "message": "First",
        "timestamp": "2026-01-01T12:01:00Z",
    })
    memory_store.collection("tickets").document("ticket-2").set({
        "ticket_id": "ticket-2",
        "conversation_id": "conversation-2",
        "status": "Open",
    })
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "agent-1",
        "email": "agent@example.com",
        "name": "Agent",
        "role": "support_agent",
    }
    try:
        listed = client.get("/api/admin/conversations")
        detail = client.get("/api/admin/conversations/conversation-2")
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert listed.status_code == 200
    assert listed.json()["items"][0]["ticket_ids"] == ["ticket-2"]
    assert [message["message"] for message in detail.json()["messages"]] == [
        "First",
        "Second",
    ]
    assert detail.json()["messages"][1]["agent_activity"][0]["status"] == "needs_customer"
    assert detail.json()["tickets"][0]["ticket_id"] == "ticket-2"


def test_duplicate_complaint_matching_ignores_case_and_extra_whitespace():
    user = {"uid": "customer-1", "role": "customer", "email": "customer@example.com"}
    memory_store.collection("conversations").document("conversation-1").set({
        "customer_id": "customer-1",
    })
    payload = TicketCreate(
        subject="Damaged delivery",
        description="The item arrived damaged",
        conversation_id="conversation-1",
    )
    first = create_ticket(payload, user)
    duplicate = create_ticket(TicketCreate(
        subject="damaged delivery",
        description="  THE item   arrived damaged ",
        conversation_id="conversation-1",
    ), user)
    assert duplicate["duplicate"] is True
    assert duplicate["ticket_id"] == first["ticket_id"]
    assert len(memory_store.data["tickets"]) == 1


def test_customer_cannot_use_staff_role():
    try:
        require_staff({"uid": "customer-1", "role": "customer"})
        assert False, "customer should be rejected"
    except HTTPException as exc:
        assert exc.status_code == 403


def test_support_agent_and_admin_are_staff():
    assert require_staff({"uid": "agent-1", "role": "support_agent"})["role"] == "support_agent"
    assert require_staff({"uid": "admin-1", "role": "admin"})["role"] == "admin"


def test_customer_profile_sync_preserves_role_and_rejects_admin_only():
    memory_store.data.setdefault("users", {})
    memory_store.data["users"]["customer-1"] = {
        "uid": "customer-1",
        "name": "Existing Name",
        "email": "customer@example.com",
        "role": "customer",
        "created_at": "existing",
    }
    result = sync_me(CustomerUpdate(name="Updated Name"), {
        "uid": "customer-1",
        "email": "customer@example.com",
        "name": "Updated Name",
    })
    assert result["role"] == "customer"
    assert result["name"] == "Updated Name"
    assert result["created_at"] == "existing"
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "customer-1",
        "email": "customer@example.com",
        "name": "Updated Name",
        "role": "customer",
    }
    try:
        malicious_role = client.post(
            "/api/customers/me/sync",
            json={"name": "Updated Name", "role": "admin"},
        )
        require_admin({"uid": "agent-1", "role": "support_agent"})
        assert False, "support agent should not access admin settings"
    except HTTPException as exc:
        assert exc.status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert malicious_role.status_code == 200
    assert malicious_role.json()["role"] == "customer"


def test_agentic_adapter_maps_structured_result(monkeypatch):
    class FakeResult:
        def model_dump(self):
            return {
                "reply": "Check the tracking page for the latest carrier update.",
                "intent": "delivery_status",
                "category": "shipping",
                "sentiment": "neutral",
                "priority": "urgent",
                "confidence": 0.88,
                "resolved": False,
                "needs_ticket": True,
                "needs_escalation": True,
                "sources": [
                    {"document_name": "delivery.txt", "category": "shipping"}
                ],
            }

    calls = []

    async def fake_process_complaint(customer_id, conversation_id, message, **kwargs):
        calls.append((customer_id, conversation_id, message))
        return FakeResult()

    monkeypatch.setattr(ai_service.settings, "gemini_api_key", SecretStr("test-key"))
    monkeypatch.setattr(ai_service, "process_complaint", fake_process_complaint)
    result = asyncio.run(ai_service.process_message("c-1", "conv-1", "Where is my order?"))

    assert calls == [("c-1", "conv-1", "Where is my order?")]
    assert result["priority"] == "critical"
    assert result["sources"] == ["delivery.txt · shipping"]
    assert result["needs_ticket"] is True
    assert result["agent_activity"] == []


def test_agentic_adapter_reports_missing_gemini_configuration(monkeypatch):
    async def unexpected_call(*args):
        raise AssertionError("AI workflow must not run without the configured key")

    monkeypatch.setattr(ai_service.settings, "gemini_api_key", SecretStr(""))
    monkeypatch.setattr(ai_service, "process_complaint", unexpected_call)
    result = asyncio.run(ai_service.process_message("c-1", "conv-1", "Hello"))

    assert result["unavailable"] is True
    assert result["needs_ticket"] is True
    assert result["needs_escalation"] is True


def test_ai_unavailable_response_offers_ticket_consent_without_creating_ticket(monkeypatch):
    monkeypatch.setattr(ai_service.settings, "gemini_api_key", SecretStr(""))
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "offline-customer",
        "email": "customer@example.com",
        "name": "Customer",
        "role": "customer",
    }
    try:
        response = client.post(
            "/api/chat/message",
            json={"message": "My delivery arrived damaged."},
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 200
    assert response.json()["consent_required"] is True
    assert response.json()["needs_escalation"] is True
    assert response.json()["agent_activity"][0]["status"] == "unavailable"
    assert len(memory_store.data["tickets"]) == 0


def test_chat_recommends_ticket_but_waits_for_customer_consent(monkeypatch):
    calls = []

    async def fake_process_message(customer_id, conversation_id, message, **kwargs):
        calls.append((customer_id, conversation_id, message))
        issue_summary = (
            "The package arrived without its charger."
            if "charger" in message.lower()
            else "The delivery arrived damaged."
        )
        return {
            "reply": "A support specialist should review this complaint.",
            "intent": "damaged_item",
            "category": "returns",
            "priority": "high",
            "confidence": 0.9,
            "resolved": False,
            "needs_ticket": True,
            "needs_escalation": True,
            "sources": ["damaged-missing-items.txt: returns"],
            "issue_summary": issue_summary,
            "requested_outcome": "A replacement",
            "agent_activity": [{
                "step": "next_step",
                "status": "needs_human",
                "title": "Next step",
                "detail": "Support review is recommended.",
            }],
        }

    monkeypatch.setattr(chat_api, "process_message", fake_process_message)
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "consent-customer",
        "email": "customer@example.com",
        "name": "Customer",
        "role": "customer",
    }
    memory_store.data.setdefault("ai_settings", {}).clear()
    memory_store.data.setdefault("conversations", {}).clear()
    memory_store.data.setdefault("messages", {}).clear()
    memory_store.data.setdefault("tickets", {}).clear()
    try:
        response = client.post("/api/chat/message", json={"message": "My delivery arrived damaged"})
        assert response.status_code == 200
        result = response.json()
        assert result["consent_required"] is True
        assert result["ticket"] is None
        assert result["conversation_id"] != "pending"
        assert result["issue_summary"] == "The delivery arrived damaged."
        assert result["requested_outcome"] == "A replacement"
        assert result["agent_activity"][0]["status"] == "needs_human"
        assistant_message = next(
            item for item in memory_store.data["messages"].values()
            if item.get("sender") == "assistant"
        )
        assert assistant_message["agent_activity"] == result["agent_activity"]
        assert calls == [
            ("consent-customer", result["conversation_id"], "My delivery arrived damaged")
        ]
        assert len(memory_store.data["tickets"]) == 0

        consent = {
            "subject": "My delivery arrived damaged",
            "description": "My delivery arrived damaged",
            "category": "returns",
            "priority": "High",
            "conversation_id": result["conversation_id"],
            "assistant_message_id": result["assistant_message_id"],
        }
        created = client.post("/api/tickets", json=consent)
        assert created.status_code == 200
        assert created.json()["customer_id"] == "consent-customer"
        assert len(memory_store.data["tickets"]) == 1

        duplicate = client.post("/api/chat/message", json={
            "conversation_id": result["conversation_id"],
            "message": "My delivery arrived damaged",
        })
        assert duplicate.status_code == 200
        assert duplicate.json()["ticket"]["duplicate"] is True
        assert duplicate.json()["consent_required"] is False
        assert "no duplicate ticket was created" in duplicate.json()["agent_activity"][-1]["detail"]
        assert len(memory_store.data["tickets"]) == 1

        distinct = client.post("/api/chat/message", json={
            "conversation_id": result["conversation_id"],
            "message": "My package arrived without the charger",
        })
        assert distinct.status_code == 200
        assert distinct.json()["ticket"] is None
        assert distinct.json()["consent_required"] is True
        assert len(memory_store.data["tickets"]) == 1
    finally:
        app.dependency_overrides.pop(get_current_user, None)
