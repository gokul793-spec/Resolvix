from fastapi import APIRouter, Depends, HTTPException

from app.database.firestore import db, now_iso
from app.dependencies import get_current_user, require_customer, require_staff
from app.schemas import CustomerUpdate

router = APIRouter(prefix="/api", tags=["customers"])


@router.post("/customers/me/sync")
def sync_me(payload: CustomerUpdate, user=Depends(require_customer)):
    now = now_iso()
    snapshot = db.collection("users").document(user["uid"]).get()
    existing = snapshot.to_dict() if snapshot.exists else {}
    existing_role = existing.get("role")
    role = existing_role if existing_role in ("customer", "support_agent", "admin") else "customer"
    updates = {
        "uid": user["uid"],
        "name": payload.name or existing.get("name") or user["name"],
        "email": existing.get("email") or user["email"],
        "role": role,
        "updated_at": now,
    }
    if not snapshot.exists:
        updates["created_at"] = now
    else:
        updates["created_at"] = existing.get("created_at") or now
    db.collection("users").document(user["uid"]).set(updates, merge=True)
    return updates


@router.get("/customers/me")
def me(user=Depends(require_customer)):
    snapshot = db.collection("users").document(user["uid"]).get()
    profile = snapshot.to_dict() if snapshot.exists else {}
    profile.update({"uid": user["uid"], "email": user["email"], "role": user["role"], "name": profile.get("name") or user["name"]})
    return profile


@router.patch("/customers/me")
def update_me(payload: CustomerUpdate, user=Depends(require_customer)):
    updates = {key: value for key, value in payload.model_dump().items() if value is not None}
    updates["updated_at"] = now_iso()
    db.collection("users").document(user["uid"]).set(updates, merge=True)
    return {"uid": user["uid"], "email": user["email"], "role": user["role"], **updates}


@router.get("/admin/customers")
def customers(user=Depends(require_staff)):
    items = []
    for snapshot in db.collection("users").stream():
        record = snapshot.to_dict()
        if record.get("role", "customer") != "customer":
            continue
        record["uid"] = snapshot.id
        record.pop("password", None)
        customer_tickets = [t.to_dict() for t in db.collection("tickets").stream()
                            if t.to_dict().get("customer_id") == snapshot.id]
        record["ticket_count"] = len(customer_tickets)
        record["open_tickets"] = len([t for t in customer_tickets if t.get("status") not in ("Resolved", "Closed")])
        record["resolved_tickets"] = len([t for t in customer_tickets if t.get("status") == "Resolved"])
        items.append(record)
    return {"items": items}


@router.get("/admin/customers/{customer_id}")
def customer_detail(customer_id: str, user=Depends(require_staff)):
    snapshot = db.collection("users").document(customer_id).get()
    if not snapshot.exists:
        raise HTTPException(status_code=404, detail="Customer not found")
    record = snapshot.to_dict()
    record.pop("password", None)
    tickets = []
    conversations = []
    for ticket in db.collection("tickets").stream():
        if ticket.to_dict().get("customer_id") == customer_id:
            item = ticket.to_dict()
            item["ticket_id"] = ticket.id
            tickets.append(item)
    for conversation in db.collection("conversations").stream():
        if conversation.to_dict().get("customer_id") == customer_id:
            conversations.append(conversation.to_dict())
    return {"customer": record, "tickets": tickets, "conversations": conversations}
