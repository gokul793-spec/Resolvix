"""Validated input and output models used by the complaint workflow."""

from typing import Literal

from pydantic import BaseModel, Field


IssueType = Literal[
    "order_tracking",
    "order_cancellation",
    "delivery_delay",
    "returns_exchange",
    "refund_request",
    "payment_failure",
    "duplicate_payment",
    "damaged_or_incorrect_product",
    "product_availability",
    "warranty",
    "general_complaint",
    "human_support",
    "ticket_status",
    "general_policy",
    "other",
]


class Classification(BaseModel):
    intent: str = Field(description="The customer's main reason for contacting support.")
    category: str = Field(description="The relevant ShopSphere support or policy category.")
    issue_type: IssueType = Field(
        description="The closest supported customer-support issue type."
    )
    order_lookup_required: bool = Field(
        description=(
            "Whether answering this specific request requires the customer's own order "
            "record. General policy questions do not require an order lookup."
        )
    )
    ticket_status_requested: bool = Field(
        description="Whether the customer is asking about an existing support ticket."
    )
    sentiment: Literal["positive", "neutral", "negative", "mixed"]
    priority: Literal["low", "medium", "high", "urgent"]
    confidence: float = Field(ge=0, le=1)
    issue_summary: str = Field(
        default="",
        max_length=400,
        description=(
            "A brief, factual summary addressed to the customer in second person, "
            "never phrased as 'the customer says'."
        ),
    )
    requested_outcome: str | None = Field(
        default=None,
        max_length=200,
        description="What the customer wants support to do, if stated.",
    )
    missing_information: list[str] = Field(
        default_factory=list,
        max_length=5,
        description="Essential information still needed to investigate the request.",
    )


class ResolutionDraft(BaseModel):
    reply: str = Field(description="A concise, professional reply to the customer.")
    resolved: bool = Field(
        description="Whether the issue is answered without requiring an unperformed backend action."
    )
    requires_human: bool
    clarification_needed: bool = False
    clarification_question: str | None = Field(default=None, max_length=240)


class ResolutionEvaluation(BaseModel):
    approved: bool
    policy_supported: bool
    requires_human: bool
    confidence: float = Field(ge=0, le=1)


class SourceInfo(BaseModel):
    document_name: str
    category: str
    chunk_number: int = Field(ge=0)
    relevance: float = Field(ge=0, le=1)
    version: str = "unversioned"
    approval_status: str = "unverified"
    effective_from: str | None = None
    effective_until: str | None = None


class AgentActivity(BaseModel):
    step: Literal[
        "understanding",
        "order_check",
        "ticket_check",
        "policy_search",
        "response_review",
        "next_step",
    ]
    status: Literal[
        "completed",
        "not_needed",
        "not_found",
        "unavailable",
        "needs_customer",
        "needs_human",
    ]
    title: str = Field(max_length=80)
    detail: str = Field(max_length=240)


class ComplaintResult(BaseModel):
    reply: str
    intent: str
    category: str
    issue_type: IssueType = "other"
    sentiment: Literal["positive", "neutral", "negative", "mixed"]
    priority: Literal["low", "medium", "high", "urgent"]
    confidence: float = Field(ge=0, le=1)
    resolved: bool
    needs_ticket: bool
    needs_escalation: bool
    sources: list[SourceInfo]
    order_lookup_status: Literal[
        "not_requested",
        "identifier_required",
        "verified",
        "not_found",
        "unavailable",
    ] = "not_requested"
    ticket_lookup_status: Literal[
        "not_requested",
        "found",
        "not_found",
        "unavailable",
    ] = "not_requested"
    verified_order_id: str | None = None
    escalation_reasons: list[str] = Field(default_factory=list)
    issue_summary: str = ""
    requested_outcome: str | None = None
    missing_information: list[str] = Field(default_factory=list)
    clarification_needed: bool = False
    clarification_question: str | None = None
    agent_activity: list[AgentActivity] = Field(default_factory=list)
