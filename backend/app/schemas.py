from typing import Optional, Literal
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str = Field(min_length=1, max_length=4000)


class ChatFeedback(BaseModel):
    rating: Literal["helpful", "not_helpful"]


class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=4000)
    category: str = "general"
    priority: Literal["Low", "Medium", "High", "Critical"] = "Medium"
    conversation_id: Optional[str] = None
    assistant_message_id: Optional[str] = None


class TicketUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_to: Optional[str] = None


class TicketNote(BaseModel):
    note: str = Field(min_length=1, max_length=4000)


class CustomerUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=30)


class AISettingsUpdate(BaseModel):
    policy_answering_enabled: Optional[bool] = None
    resolution_suggestions_enabled: Optional[bool] = None
    automatic_ticket_creation_enabled: Optional[bool] = None
    escalation_recommendations_enabled: Optional[bool] = None
    high_priority_ai_handling_enabled: Optional[bool] = None
