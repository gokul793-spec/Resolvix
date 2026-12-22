import uuid
from fastapi import APIRouter, Depends, HTTPException

from app.database.firestore import db, now_iso
from app.dependencies import get_current_user, require_customer, require_staff
from app.schemas import TicketCreate, TicketUpdate, TicketNote
from app.services.ticket_deduplication import find_active_ticket, normalize_complaint

router = APIRouter(prefix="/api", tags=["tickets"])


@router.post("/tickets")
def create_ticket(payload: TicketCreate, user=Depends(require_customer)):
    ai_message = None
    complaint_message = None
    if payload.conversation_id:
        conversation_snapshot = db.collection("conversations").document(
            payload.conversation_id
        ).get()
        if (
            not conversation_snapshot.exists
            or conversation_snapshot.to_dict().get("customer_id") != user["uid"]
        ):
            raise HTTPException(status_code=404, detail="Conversation not found.")

    if payload.assistant_message_id:
        message_snapshot = db.collection("messages").document(
            payload.assistant_message_id
        ).get()
        if not message_snapshot.exists:
            raise HTTPException(status_code=404, detail="Support recommendation not found.")
        ai_message = message_snapshot.to_dict()
        if (
            ai_message.get("sender") != "assistant"
            or ai_message.get("customer_id") != user["uid"]
            or not ai_message.get("needs_ticket")
            or ai_message.get("conversation_id") != payload.conversation_id
        ):
            raise HTTPException(
                status_code=403,
                detail="This support recommendation cannot create a ticket.",
            )
        customer_message_id = ai_message.get("triggering_customer_message_id")
        if customer_message_id:
            customer_snapshot = db.collection("messages").document(
                customer_message_id
            ).get()
            if (
                not customer_snapshot.exists
                or customer_snapshot.to_dict().get("sender") != "customer"
                or customer_snapshot.to_dict().get("customer_id") != user["uid"]
                or customer_snapshot.to_dict().get("conversation_id")
                != payload.conversation_id
            ):
                raise HTTPException(
                    status_code=400,
                    detail="The support recommendation has no matching customer message.",
                )
            complaint_message = customer_snapshot.to_dict().get("message", "")

    issue_summary = (
        (ai_message or {}).get("issue_summary")
        or complaint_message
        or payload.description
    )
    complaint_key = normalize_complaint(issue_summary)
    ticket_category = (
        (ai_message or {}).get("issue_type")
        or (ai_message or {}).get("category")
        or payload.category
    )
    ai_priority = str((ai_message or {}).get("priority") or "").casefold()
    priority_map = {
        "low": "Low",
        "medium": "Medium",
        "high": "High",
        "urgent": "Critical",
        "critical": "Critical",
    }
    ticket_priority = priority_map.get(ai_priority, payload.priority)

    if payload.conversation_id:
        existing = find_active_ticket(
            db, user["uid"], payload.conversation_id, complaint_key
        )
        if existing:
            return existing
    ticket_id = str(uuid.uuid4())
    description = payload.description
    if ai_message:
        description = f"{issue_summary}\n\nCustomer message: {complaint_message or payload.description}"
    ticket = {
        "ticket_id": ticket_id,
        "customer_id": user["uid"],
        "conversation_id": payload.conversation_id,
        "subject": (
            issue_summary or (ai_message or {}).get("category") or payload.subject
        )[:200],
        "description": description[:4000],
        "complaint_key": complaint_key,
        "category": ticket_category,
        "priority": ticket_priority,
        "status": "Open",
        "assigned_to": None,
        "ai_summary": (ai_message or {}).get("issue_summary"),
        "order_id": (ai_message or {}).get("verified_order_id"),
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    db.collection("tickets").document(ticket_id).set(ticket)
    return ticket


@router.get("/tickets/my")
def my_tickets(user=Depends(require_customer)):
    items = []
    for snapshot in db.collection("tickets").stream():
        item = snapshot.to_dict()
        if item.get("customer_id") == user["uid"]:
            item["ticket_id"] = snapshot.id
            items.append(item)
    return {"items": sorted(items, key=lambda x: x.get("created_at", ""), reverse=True)}


@router.get("/tickets/{ticket_id}")
def ticket_detail(ticket_id: str, user=Depends(get_current_user)):
    snapshot = db.collection("tickets").document(ticket_id).get()
    if not snapshot.exists:
        raise HTTPException(status_code=404, detail="Ticket not found")
    item = snapshot.to_dict()
    if item.get("customer_id") != user["uid"] and user["role"] not in ("support_agent", "admin"):
        raise HTTPException(status_code=403, detail="Not authorized")
    item["ticket_id"] = snapshot.id
    return item


@router.get("/admin/tickets")
def admin_tickets(user=Depends(require_staff)):
    items = []
    for snapshot in db.collection("tickets").stream():
        item = snapshot.to_dict()
        item["ticket_id"] = snapshot.id
        items.append(item)
    return {"items": sorted(items, key=lambda x: x.get("created_at", ""), reverse=True)}


@router.patch("/admin/tickets/{ticket_id}")
def update_ticket(ticket_id: str, payload: TicketUpdate, user=Depends(require_staff)):
    snapshot = db.collection("tickets").document(ticket_id).get()
    if not snapshot.exists:
        raise HTTPException(status_code=404, detail="Ticket not found")
    updates = {key: value for key, value in payload.model_dump().items() if value is not None}
    updates["updated_at"] = now_iso()
    db.collection("tickets").document(ticket_id).set(updates, merge=True)
    result = snapshot.to_dict()
    result.update(updates)
    result["ticket_id"] = ticket_id
    return result


@router.post("/admin/tickets/{ticket_id}/notes")
def add_note(ticket_id: str, payload: TicketNote, user=Depends(require_staff)):
    if not db.collection("tickets").document(ticket_id).get().exists:
        raise HTTPException(status_code=404, detail="Ticket not found")
    note_id = str(uuid.uuid4())
    note = {"note_id": note_id, "ticket_id": ticket_id, "staff_id": user["uid"], "note": payload.note, "created_at": now_iso()}
    db.collection("ticket_notes").document(note_id).set(note)
    return note


@router.get("/admin/tickets/{ticket_id}/notes")
def list_ticket_notes(ticket_id: str, user=Depends(require_staff)):
    if not db.collection("tickets").document(ticket_id).get().exists:
        raise HTTPException(status_code=404, detail="Ticket not found")
    items = []
    for snapshot in db.collection("ticket_notes").stream():
        note = snapshot.to_dict()
        if note.get("ticket_id") == ticket_id:
            note["note_id"] = snapshot.id
            items.append(note)
    items.sort(key=lambda item: item.get("created_at", ""))
    return {"items": items}


@router.post("/admin/tickets/{ticket_id}/assign")
def assign_ticket(ticket_id: str, assigned_to: str, user=Depends(require_staff)):
    if not db.collection("tickets").document(ticket_id).get().exists:
        raise HTTPException(status_code=404, detail="Ticket not found")
    db.collection("tickets").document(ticket_id).set({"assigned_to": assigned_to, "updated_at": now_iso()}, merge=True)
    return {"ticket_id": ticket_id, "assigned_to": assigned_to}
