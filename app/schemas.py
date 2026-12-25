from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool

Status = Literal[
    "under_review", "returned_for_revision", "checking", "awaiting_approval",
    "approved", "published", "rejected", "expired", "recalled_by_author",
]
TextResult = Literal["approved", "revision"]
LegalResult = Literal["approved", "revision", "rejected"]


class ArticleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1)
    content: str = Field(min_length=1)


class ActionData(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    comment: str | None = None
    originality: Decimal | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    ai_content: Decimal | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    topic_matches: StrictBool | None = None
    revision_required: StrictBool | None = None
    new_content: str | None = Field(default=None, min_length=1)
    proofreading_result: TextResult | None = None
    legal_result: LegalResult | None = None


class Article(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: int
    status: Status
    created_at: datetime
    updated_at: datetime
    title: str
    author: str
    content: str
    version: int
    review_completed: bool
    originality: Decimal | None
    ai_content: Decimal | None
    topic_matches: bool | None
    revision_required: bool | None
    revision_count: int
    proofreading_result: TextResult | None
    legal_result: LegalResult | None


class HistoryEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    article_id: UUID
    action: str
    from_status: Status | None
    to_status: Status
    actor_role: str
    actor: str
    comment: str | None
    occurred_at: datetime
    version: int
    content: str | None


class ArticleList(BaseModel):
    items: list[Article]
    total: int


class Actions(BaseModel):
    actions: list[str]


class Health(BaseModel):
    status: str
    db: str


class ErrorResponse(BaseModel):
    error: str
    detail: str
