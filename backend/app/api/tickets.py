import uuid
from fastapi import APIRouter, Depends, HTTPException

from app.database.firestore import db, now_iso
from app.dependencies import get_current_user, require_customer, require_staff
from app.schemas import TicketCreate, TicketUpdate, TicketNote
from app.services.ticket_deduplication import find_active_ticket

router = APIRouter(prefix="/api", tags=["tickets"])


@router.post("/tickets")
def create_ticket(payload: TicketCreate, user=Depends(require_customer)):
    if payload.conversation_id:
        existing = find_active_ticket(
            db, user["uid"], payload.conversation_id, payload.description
        )
        if existing:
            return existing
    ticket_id = str(uuid.uuid4())
    ticket = {
        "ticket_id": ticket_id,
        "customer_id": user["uid"],
        "conversation_id": payload.conversation_id,
        "subject": payload.subject,
        "description": payload.description,
        "category": payload.category,
        "priority": payload.priority,
        "status": "Open",
        "assigned_to": None,
        "ai_summary": None,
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
