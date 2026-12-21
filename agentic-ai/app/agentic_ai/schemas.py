"""Validated input and output models used by the complaint workflow."""

from typing import Literal

from pydantic import BaseModel, Field


class Classification(BaseModel):
    intent: str = Field(description="The customer's main reason for contacting support.")
    category: str = Field(description="The relevant ShopSphere support or policy category.")
    sentiment: Literal["positive", "neutral", "negative", "mixed"]
    priority: Literal["low", "medium", "high", "urgent"]
    confidence: float = Field(ge=0, le=1)


class ResolutionDraft(BaseModel):
    reply: str = Field(description="A concise, professional reply to the customer.")
    resolved: bool = Field(
        description="Whether the issue is answered without requiring an unperformed backend action."
    )
    requires_human: bool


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


class ComplaintResult(BaseModel):
    reply: str
    intent: str
    category: str
    sentiment: Literal["positive", "neutral", "negative", "mixed"]
    priority: Literal["low", "medium", "high", "urgent"]
    confidence: float = Field(ge=0, le=1)
    resolved: bool
    needs_ticket: bool
    needs_escalation: bool
    sources: list[SourceInfo]
