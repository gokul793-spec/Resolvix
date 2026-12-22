"""Asynchronous entry point for the Resolvix complaint workflow."""

import logging
from collections.abc import Callable

from app.agentic_ai.schemas import ComplaintResult
from app.agentic_ai.llm import GeminiService
from app.agentic_ai.rag import PolicyRetriever
from app.agentic_ai.workflow import ComplaintState, build_workflow

logger = logging.getLogger(__name__)
_workflow = None


async def process_complaint(
    customer_id: str,
    conversation_id: str,
    message: str,
    *,
    history: list[dict[str, str]] | None = None,
    order_lookup: Callable[[str, str], dict[str, object] | None] | None = None,
    ticket_lookup: Callable[
        [str, str | None], dict[str, object] | None
    ] | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> ComplaintResult:
    """Classify, ground, draft, evaluate, and recommend next steps for a complaint."""
    global _workflow
    if not message.strip():
        raise ValueError("message must not be empty.")
    if _workflow is None:
        _workflow = build_workflow(
            llm=GeminiService(api_key=api_key, model=model),
            retriever=PolicyRetriever(),
        )

    logger.info("Processing complaint")
    state: ComplaintState = await _workflow.ainvoke(
        {
            "customer_id": customer_id,
            "conversation_id": conversation_id,
            "message": message,
            "history": history or [],
            "order_lookup": order_lookup,
            "ticket_lookup": ticket_lookup,
        }
    )
    return ComplaintResult.model_validate(state["result"])
