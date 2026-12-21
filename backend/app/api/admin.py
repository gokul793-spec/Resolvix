from collections import Counter
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends

from app.database.firestore import db, now_iso
from app.dependencies import require_staff, require_admin
from app.schemas import AISettingsUpdate

router = APIRouter(prefix="/api/admin", tags=["admin"])

DEFAULT_SETTINGS = {
    "policy_answering_enabled": True,
    "resolution_suggestions_enabled": True,
    "automatic_ticket_creation_enabled": True,
    "escalation_recommendations_enabled": True,
    "high_priority_ai_handling_enabled": True,
    "updated_by": None,
    "updated_at": None,
}


@router.get("/me")
def me(user=Depends(require_staff)):
    return {
        "uid": user["uid"],
        "email": user["email"],
        "name": user["name"],
        "role": user["role"],
    }


@router.get("/dashboard/stats")
def dashboard_stats(user=Depends(require_staff)):
    tickets = [snapshot.to_dict() for snapshot in db.collection("tickets").stream()]
    today = datetime.utcnow().date().isoformat()
    return {
        "total": len(tickets),
        "open": len([t for t in tickets if t.get("status") == "Open"]),
        "pending": len([t for t in tickets if t.get("status") in ("Pending", "In Progress")]),
        "resolved": len([t for t in tickets if t.get("status") in ("Resolved", "Closed")]),
        "high_priority": len([t for t in tickets if t.get("priority") in ("High", "Critical")]),
        "created_today": len([t for t in tickets if str(t.get("created_at", "")).startswith(today)]),
    }


@router.get("/dashboard/activity")
def dashboard_activity(user=Depends(require_staff)):
    tickets = []
    for snapshot in db.collection("tickets").stream():
        item = snapshot.to_dict()
        item["ticket_id"] = snapshot.id
        tickets.append(item)
    tickets.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return {"items": tickets[:10]}


@router.get("/dashboard/analytics")
def dashboard_analytics(user=Depends(require_staff)):
    tickets = [snapshot.to_dict() for snapshot in db.collection("tickets").stream()]
    statuses = Counter(ticket.get("status", "Open") for ticket in tickets)
    priorities = Counter(ticket.get("priority", "Medium") for ticket in tickets)
    today = datetime.utcnow().date()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    volume = {day: 0 for day in days}
    for ticket in tickets:
        try:
            created = datetime.fromisoformat(
                str(ticket.get("created_at", "")).replace("Z", "+00:00")
            ).date()
        except (TypeError, ValueError):
            continue
        if created in volume:
            volume[created] += 1
    return {
        "status_distribution": [{"name": key, "value": value} for key, value in statuses.items()],
        "priority_distribution": [{"name": key, "value": value} for key, value in priorities.items()],
        "ticket_volume": [
            {"date": day.isoformat(), "label": day.strftime("%a"), "value": volume[day]}
            for day in days
        ],
    }


@router.get("/ai/quality")
def ai_quality(user=Depends(require_staff)):
    feedback = [
        snapshot.to_dict()
        for snapshot in db.collection("message_feedback").stream()
    ]
    responses = [
        snapshot.to_dict()
        for snapshot in db.collection("messages").stream()
        if snapshot.to_dict().get("sender") == "assistant"
        and snapshot.to_dict().get("intent")
    ]
    ratings = Counter(item.get("rating") for item in feedback)
    latency_values = [
        float(item["latency_ms"])
        for item in responses
        if isinstance(item.get("latency_ms"), (int, float))
    ]
    recent = sorted(
        (
            {
                "message_id": item.get("message_id"),
                "conversation_id": item.get("conversation_id"),
                "rating": item.get("rating"),
                "updated_at": item.get("updated_at"),
            }
            for item in feedback
            if item.get("rating") in {"helpful", "not_helpful"}
        ),
        key=lambda item: item.get("updated_at") or "",
        reverse=True,
    )
    return {
        "total": len(recent),
        "helpful": ratings["helpful"],
        "not_helpful": ratings["not_helpful"],
        "recent": recent[:10],
        "ai_responses": len(responses),
        "average_latency_ms": (
            round(sum(latency_values) / len(latency_values))
            if latency_values
            else None
        ),
        "unavailable": sum(item.get("intent") == "service_unavailable" for item in responses),
        "ticket_recommendations": sum(item.get("needs_ticket", False) for item in responses),
        "escalations": sum(item.get("needs_escalation", False) for item in responses),
        "responses_with_policy_sources": sum(bool(item.get("source_details")) for item in responses),
    }


@router.get("/conversations")
def conversations(user=Depends(require_staff)):
    items = []
    for snapshot in db.collection("conversations").stream():
        conversation = snapshot.to_dict()
        conversation["conversation_id"] = snapshot.id
        messages = [
            message.to_dict()
            for message in db.collection("messages").stream()
            if message.to_dict().get("conversation_id") == snapshot.id
        ]
        related_tickets = [
            ticket.to_dict()
            for ticket in db.collection("tickets").stream()
            if ticket.to_dict().get("conversation_id") == snapshot.id
        ]
        conversation["message_count"] = len(messages)
        conversation["ticket_ids"] = [
            ticket.get("ticket_id", "")
            for ticket in related_tickets
            if ticket.get("ticket_id")
        ]
        items.append(conversation)
    items.sort(key=lambda item: item.get("updated_at", ""), reverse=True)
    return {"items": items}


@router.get("/conversations/{conversation_id}")
def conversation_detail(conversation_id: str, user=Depends(require_staff)):
    conversation_snapshot = db.collection("conversations").document(conversation_id).get()
    if not conversation_snapshot.exists:
        return {"conversation": None, "messages": [], "tickets": []}
    messages = []
    for snapshot in db.collection("messages").stream():
        message = snapshot.to_dict()
        if message.get("conversation_id") == conversation_id:
            message["message_id"] = snapshot.id
            messages.append(message)
    messages.sort(key=lambda message: message.get("timestamp", ""))
    tickets = []
    for snapshot in db.collection("tickets").stream():
        ticket = snapshot.to_dict()
        if ticket.get("conversation_id") == conversation_id:
            ticket["ticket_id"] = snapshot.id
            tickets.append(ticket)
    conversation = conversation_snapshot.to_dict()
    conversation["conversation_id"] = conversation_snapshot.id
    return {"conversation": conversation, "messages": messages, "tickets": tickets}


@router.get("/settings")
def get_settings(user=Depends(require_admin)):
    snapshot = db.collection("ai_settings").document("global").get()
    settings = dict(DEFAULT_SETTINGS)
    if snapshot.exists:
        settings.update(snapshot.to_dict())
    return settings


@router.patch("/settings")
def update_settings(payload: AISettingsUpdate, user=Depends(require_admin)):
    updates = {key: value for key, value in payload.model_dump().items() if value is not None}
    updates.update({"updated_by": user["uid"], "updated_at": now_iso()})
    db.collection("ai_settings").document("global").set(updates, merge=True)
    snapshot = db.collection("ai_settings").document("global").get()
    settings = dict(DEFAULT_SETTINGS)
    settings.update(snapshot.to_dict())
    return settings
