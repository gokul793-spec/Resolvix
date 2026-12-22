def normalize_complaint(value: str) -> str:
    return " ".join(value.casefold().split())


def find_active_ticket(db, customer_id: str, conversation_id: str, complaint: str):
    normalized_complaint = normalize_complaint(complaint)
    if not normalized_complaint:
        return None

    for snapshot in db.collection("tickets").stream():
        ticket = snapshot.to_dict()
        if (
            ticket.get("customer_id") != customer_id
            or ticket.get("conversation_id") != conversation_id
            or ticket.get("status") in ("Resolved", "Closed")
        ):
            continue
        existing_complaint = normalize_complaint(
            ticket.get("complaint_key")
            or ticket.get("ai_summary")
            or ticket.get("description")
            or ticket.get("subject")
            or ""
        )
        if existing_complaint == normalized_complaint:
            ticket["ticket_id"] = snapshot.id
            ticket["duplicate"] = True
            return ticket
    return None
