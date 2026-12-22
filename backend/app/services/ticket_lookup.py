_TICKET_FIELDS = (
    "ticket_id",
    "subject",
    "status",
    "category",
    "priority",
    "updated_at",
)


def lookup_customer_ticket(db, customer_id: str, ticket_id: str | None = None):
    if ticket_id:
        snapshot = db.collection("tickets").document(ticket_id).get()
        if not snapshot.exists:
            return None
        ticket = snapshot.to_dict()
        if ticket.get("customer_id") != customer_id:
            return None
        ticket["ticket_id"] = snapshot.id
        return {key: ticket[key] for key in _TICKET_FIELDS if key in ticket}

    owned_tickets = []
    for snapshot in db.collection("tickets").stream():
        ticket = snapshot.to_dict()
        if ticket.get("customer_id") != customer_id:
            continue
        ticket["ticket_id"] = snapshot.id
        owned_tickets.append(ticket)
    if not owned_tickets:
        return None
    latest = max(
        owned_tickets,
        key=lambda item: item.get("updated_at") or item.get("created_at") or "",
    )
    return {key: latest[key] for key in _TICKET_FIELDS if key in latest}
