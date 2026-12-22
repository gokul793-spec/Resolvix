import uuid
from fastapi import APIRouter, Depends, HTTPException

from app.database.firestore import db, now_iso
from app.dependencies import require_customer
from app.schemas import ChatFeedback, ChatRequest
from app.services.ai_service import process_message
from app.services.order_lookup import lookup_customer_order
from app.services.ticket_deduplication import find_active_ticket
from app.services.ticket_lookup import lookup_customer_ticket

router = APIRouter(prefix="/api/chat", tags=["chat"])
_MAX_AI_HISTORY_MESSAGES = 20
_MAX_AI_HISTORY_MESSAGE_CHARS = 1500


def _recent_customer_history(conversation_id: str, customer_id: str):
    snapshots = db.collection("messages").where(
        "conversation_id", "==", conversation_id
    ).stream()
    messages = []
    for snapshot in snapshots:
        item = snapshot.to_dict()
        if item.get("customer_id") not in (None, customer_id):
            continue
        if item.get("sender") not in {"customer", "assistant"} or not item.get("message"):
            continue
        messages.append({
            "sender": item["sender"],
            "message": item["message"],
            "timestamp": item.get("timestamp", ""),
            "issue_type": item.get("issue_type", ""),
            "category": item.get("category", ""),
            "issue_summary": item.get("issue_summary", ""),
        })
    messages.sort(key=lambda item: item["timestamp"])
    history = []
    for item in messages[-_MAX_AI_HISTORY_MESSAGES:]:
        entry = {
            "sender": item["sender"],
            "message": item["message"][:_MAX_AI_HISTORY_MESSAGE_CHARS],
        }
        if item["issue_summary"]:
            entry.update({
                "issue_type": item["issue_type"],
                "category": item["category"],
                "issue_summary": item["issue_summary"],
            })
        history.append(entry)
    return history


@router.post("/conversations")
def create_conversation(user=Depends(require_customer)):
    conversation_id = str(uuid.uuid4())
    db.collection("conversations").document(conversation_id).set({
        "conversation_id": conversation_id,
        "customer_id": user["uid"],
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "status": "open",
    })
    return {"conversation_id": conversation_id}


@router.get("/conversations")
def list_conversations(user=Depends(require_customer)):
    items = []
    for snapshot in db.collection("conversations").stream():
        item = snapshot.to_dict()
        if item.get("customer_id") == user["uid"]:
            items.append(item)
    return {"items": sorted(items, key=lambda x: x.get("updated_at", ""), reverse=True)}


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, user=Depends(require_customer)):
    conversation = db.collection("conversations").document(conversation_id).get()
    if not conversation.exists or conversation.to_dict().get("customer_id") != user["uid"]:
        return {"conversation": None, "messages": []}
    messages = []
    for snapshot in db.collection("messages").stream():
        item = snapshot.to_dict()
        if item.get("conversation_id") == conversation_id:
            item["message_id"] = snapshot.id
            if item.get("sender") == "assistant":
                feedback = db.collection("message_feedback").document(snapshot.id).get()
                if feedback.exists and feedback.to_dict().get("customer_id") == user["uid"]:
                    item["feedback"] = feedback.to_dict().get("rating")
            messages.append(item)
    messages.sort(key=lambda x: x.get("timestamp", ""))
    tickets = []
    for snapshot in db.collection("tickets").stream():
        ticket = snapshot.to_dict()
        if ticket.get("conversation_id") == conversation_id:
            ticket["ticket_id"] = snapshot.id
            tickets.append(ticket)
    return {"conversation": conversation.to_dict(), "messages": messages, "tickets": tickets}


@router.post("/message")
async def send_message(payload: ChatRequest, user=Depends(require_customer)):
    conversation_id = payload.conversation_id
    if conversation_id:
        conversation = db.collection("conversations").document(conversation_id).get()
        if not conversation.exists or conversation.to_dict().get("customer_id") != user["uid"]:
            conversation_id = None
    if not conversation_id:
        conversation_id = str(uuid.uuid4())
        db.collection("conversations").document(conversation_id).set({
            "conversation_id": conversation_id,
            "customer_id": user["uid"],
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "status": "open",
        })

    settings_snapshot = db.collection("ai_settings").document("global").get()
    ai_settings = settings_snapshot.to_dict() if settings_snapshot.exists else {
        "policy_answering_enabled": True,
        "resolution_suggestions_enabled": True,
        "automatic_ticket_creation_enabled": True,
        "escalation_recommendations_enabled": True,
        "high_priority_ai_handling_enabled": True,
    }
    if not ai_settings.get("policy_answering_enabled", True):
        ai = {
            "reply": "AI policy answering is currently disabled. Please create a support ticket for assistance.",
            "intent": "policy_disabled",
            "category": "support",
            "issue_type": "other",
            "priority": "medium",
            "confidence": 0,
            "resolved": False,
            "needs_ticket": True,
            "needs_escalation": True,
            "escalation_reasons": ["AI policy answering is disabled"],
            "sources": [],
            "ticket_lookup_status": "not_requested",
            "missing_information": [],
            "agent_activity": [{
                "step": "next_step",
                "status": "needs_human",
                "title": "AI policy answers are disabled",
                "detail": "A support specialist can review your request after your confirmation.",
            }],
        }
    else:
        history = _recent_customer_history(conversation_id, user["uid"])
        ai = await process_message(
            user["uid"],
            conversation_id,
            payload.message,
            history=history,
            order_lookup=lambda customer_id, order_id: lookup_customer_order(
                db, customer_id, order_id
            ),
            ticket_lookup=lambda customer_id, ticket_id: lookup_customer_ticket(
                db, customer_id, ticket_id
            ),
        )
        if not ai_settings.get("resolution_suggestions_enabled", True):
            ai["resolved"] = False
        if not ai_settings.get("escalation_recommendations_enabled", True):
            ai["needs_escalation"] = False
        if not ai_settings.get("high_priority_ai_handling_enabled", True) and str(ai.get("priority", "")).lower() in ("high", "critical"):
            ai["resolved"] = False
            ai["needs_escalation"] = True

    existing_ticket = None
    if ai.get("needs_ticket"):
        existing_ticket = find_active_ticket(
            db,
            user["uid"],
            conversation_id,
            ai.get("issue_summary") or payload.message,
        )
        if existing_ticket:
            for step in ai.get("agent_activity", []):
                if step.get("step") == "next_step":
                    step["status"] = "needs_human"
                    step["detail"] = (
                        "An active support ticket already covers this complaint; "
                        "no duplicate ticket was created."
                    )

    customer_message_id = str(uuid.uuid4())
    timestamp = now_iso()
    db.collection("messages").document(customer_message_id).set({
        "message_id": customer_message_id,
        "conversation_id": conversation_id,
        "customer_id": user["uid"],
        "sender": "customer",
        "message": payload.message,
        "timestamp": timestamp,
        "sources": [],
    })

    assistant_message_id = str(uuid.uuid4())
    db.collection("messages").document(assistant_message_id).set({
        "message_id": assistant_message_id,
        "conversation_id": conversation_id,
        "customer_id": user["uid"],
        "sender": "assistant",
        "message": ai["reply"],
        "timestamp": now_iso(),
        "intent": ai.get("intent"),
        "category": ai.get("category"),
        "issue_type": ai.get("issue_type"),
        "priority": ai.get("priority"),
        "confidence": ai.get("confidence"),
        "sources": ai.get("sources", []),
        "source_details": ai.get("source_details", []),
        "needs_ticket": ai.get("needs_ticket", False),
        "needs_escalation": ai.get("needs_escalation", False),
        "escalation_reasons": ai.get("escalation_reasons", []),
        "order_lookup_status": ai.get("order_lookup_status", "not_requested"),
        "ticket_lookup_status": ai.get("ticket_lookup_status", "not_requested"),
        "verified_order_id": ai.get("verified_order_id"),
        "missing_information": ai.get("missing_information", []),
        "latency_ms": ai.get("latency_ms"),
        "issue_summary": ai.get("issue_summary", ""),
        "requested_outcome": ai.get("requested_outcome"),
        "clarification_needed": ai.get("clarification_needed", False),
        "clarification_question": ai.get("clarification_question"),
        "agent_activity": ai.get("agent_activity", []),
        "triggering_customer_message_id": customer_message_id,
    })
    db.collection("conversations").document(conversation_id).set({
        "updated_at": now_iso()
    }, merge=True)

    return {
        "conversation_id": conversation_id,
        "reply": ai["reply"],
        "intent": ai.get("intent"),
        "category": ai.get("category"),
        "issue_type": ai.get("issue_type"),
        "priority": ai.get("priority"),
        "confidence": ai.get("confidence"),
        "resolved": ai.get("resolved", False),
        "needs_ticket": ai.get("needs_ticket", False),
        "needs_escalation": ai.get("needs_escalation", False),
        "escalation_reasons": ai.get("escalation_reasons", []),
        "sources": ai.get("sources", []),
        "source_details": ai.get("source_details", []),
        "order_lookup_status": ai.get("order_lookup_status", "not_requested"),
        "ticket_lookup_status": ai.get("ticket_lookup_status", "not_requested"),
        "verified_order_id": ai.get("verified_order_id"),
        "missing_information": ai.get("missing_information", []),
        "latency_ms": ai.get("latency_ms"),
        "issue_summary": ai.get("issue_summary", ""),
        "requested_outcome": ai.get("requested_outcome"),
        "clarification_needed": ai.get("clarification_needed", False),
        "clarification_question": ai.get("clarification_question"),
        "agent_activity": ai.get("agent_activity", []),
        "ticket": existing_ticket,
        "consent_required": bool(ai.get("needs_ticket") and not existing_ticket),
        "assistant_message_id": assistant_message_id,
    }


@router.post("/conversations/{conversation_id}/messages/{message_id}/feedback")
def rate_assistant_message(
    conversation_id: str,
    message_id: str,
    payload: ChatFeedback,
    user=Depends(require_customer),
):
    conversation = db.collection("conversations").document(conversation_id).get()
    if not conversation.exists or conversation.to_dict().get("customer_id") != user["uid"]:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    message_snapshot = db.collection("messages").document(message_id).get()
    if not message_snapshot.exists:
        raise HTTPException(status_code=404, detail="Assistant message not found.")
    message = message_snapshot.to_dict()
    if (
        message.get("conversation_id") != conversation_id
        or message.get("customer_id") != user["uid"]
        or message.get("sender") != "assistant"
    ):
        raise HTTPException(status_code=404, detail="Assistant message not found.")

    feedback_ref = db.collection("message_feedback").document(message_id)
    existing_feedback = feedback_ref.get()
    previous = existing_feedback.to_dict() if existing_feedback.exists else {}
    feedback_ref.set({
        "message_id": message_id,
        "conversation_id": conversation_id,
        "customer_id": user["uid"],
        "rating": payload.rating,
        "created_at": previous.get("created_at", now_iso()),
        "updated_at": now_iso(),
    })
    return {"message_id": message_id, "rating": payload.rating}
