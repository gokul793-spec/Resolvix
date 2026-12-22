import logging
from collections.abc import Callable
from time import perf_counter
from typing import Any

from app.config import settings
from app.agentic_ai.service import process_complaint

logger = logging.getLogger("resolvix.ai")


def _record_latency(data: dict[str, Any], started_at: float) -> dict[str, Any]:
    latency_ms = round((perf_counter() - started_at) * 1000)
    data["latency_ms"] = latency_ms
    logger.info(
        "AI request completed",
        extra={
            "ai_latency_ms": latency_ms,
            "ai_category": data.get("category"),
            "ai_priority": data.get("priority"),
            "ai_source_count": len(data.get("sources", [])),
            "ai_unavailable": data.get("unavailable", False),
        },
    )
    return data


async def process_message(
    customer_id: str,
    conversation_id: str,
    message: str,
    *,
    history: list[dict[str, str]] | None = None,
    order_lookup: Callable[[str, str], dict[str, object] | None] | None = None,
    ticket_lookup: Callable[
        [str, str | None], dict[str, object] | None
    ] | None = None,
) -> dict[str, Any]:
    started_at = perf_counter()
    api_key = settings.gemini_api_key.get_secret_value()
    if not api_key:
        logger.warning("GEMINI_API_KEY is not configured; Agentic AI request skipped")
        return _record_latency({
            "reply": "AI support is unavailable right now. Would you like me to create a support ticket for a specialist?",
            "intent": "service_unavailable",
            "category": "support",
            "issue_type": "other",
            "priority": "medium",
            "confidence": 0,
            "resolved": False,
            "needs_ticket": True,
            "needs_escalation": True,
            "escalation_reasons": ["AI service is unavailable"],
            "sources": [],
            "source_details": [],
            "ticket_lookup_status": "not_requested",
            "unavailable": True,
            "agent_activity": [{
                "step": "next_step",
                "status": "unavailable",
                "title": "AI support unavailable",
                "detail": "A support specialist can review your request after your confirmation.",
            }],
        }, started_at)
    try:
        result = await process_complaint(
            customer_id,
            conversation_id,
            message,
            history=history,
            order_lookup=order_lookup,
            ticket_lookup=ticket_lookup,
            api_key=api_key,
            model=settings.gemini_model,
        )
        data = result.model_dump()
        data["priority"] = "critical" if data["priority"] == "urgent" else data["priority"]
        data["source_details"] = data.get("sources", [])
        data.setdefault("agent_activity", [])
        data["sources"] = [
            f"{source['document_name']} · {source['category']}"
            for source in data.get("sources", [])
        ]
        return _record_latency(data, started_at)
    except Exception:
        logger.exception("Integrated Agentic AI request failed")
        return _record_latency({
            "reply": "AI support is temporarily unavailable. Your message has been saved. Would you like me to create a support ticket for a specialist?",
            "intent": "service_unavailable",
            "category": "support",
            "issue_type": "other",
            "priority": "medium",
            "confidence": 0,
            "resolved": False,
            "needs_ticket": True,
            "needs_escalation": True,
            "escalation_reasons": ["AI service is unavailable"],
            "sources": [],
            "source_details": [],
            "ticket_lookup_status": "not_requested",
            "unavailable": True,
            "agent_activity": [{
                "step": "next_step",
                "status": "unavailable",
                "title": "AI support unavailable",
                "detail": "A support specialist can review your request after your confirmation.",
            }],
        }, started_at)
