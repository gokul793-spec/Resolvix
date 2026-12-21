"""Asynchronous entry point for the Resolvix complaint workflow."""

import logging

from app.agentic_ai.schemas import ComplaintResult
from app.agentic_ai.workflow import ComplaintState, build_workflow

logger = logging.getLogger(__name__)
_workflow = None


async def process_complaint(
    customer_id: str,
    conversation_id: str,
    message: str,
) -> ComplaintResult:
    """Classify, ground, draft, evaluate, and recommend next steps for a complaint."""
    global _workflow
    if not message.strip():
        raise ValueError("message must not be empty.")
    if _workflow is None:
        _workflow = build_workflow()

    logger.info("Processing complaint")
    state: ComplaintState = await _workflow.ainvoke(
        {
            "customer_id": customer_id,
            "conversation_id": conversation_id,
            "message": message,
        }
    )
    return ComplaintResult.model_validate(state["result"])
