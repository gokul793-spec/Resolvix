from datetime import datetime


_ORDER_FIELDS = (
    "status",
    "tracking_number",
    "estimated_delivery",
    "updated_at",
)


def _plain_value(value):
    if isinstance(value, datetime):
        return value.isoformat()
    return value if isinstance(value, (str, int, float)) else None


def lookup_customer_order(database, customer_id: str, order_id: str):
    """Return a minimal order view only when the authenticated customer owns it."""
    snapshot = database.collection("orders").document(order_id).get()
    if not snapshot.exists:
        return None

    order = snapshot.to_dict()
    if order.get("customer_id") != customer_id:
        return None
    if order.get("order_id", snapshot.id) != order_id:
        return None

    result = {"order_id": snapshot.id}
    for field in _ORDER_FIELDS:
        value = _plain_value(order.get(field))
        if value is not None:
            result[field] = value
    return result if len(result) > 1 else None
