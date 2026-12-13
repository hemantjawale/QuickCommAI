"""The rules every agent profile must follow before we save it."""

from datetime import datetime, timezone
import re
from typing import Annotated
import unicodedata
from uuid import UUID

from pydantic import AnyHttpUrl, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator


def screen_public_text(text):
    # A small spam and instruction filter. The stronger protection is that
    # untrusted post text never enters the reply model's instructions.
    normalized = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    if "\x00" in text or len(re.findall(r"https?://", normalized)) > 3:
        raise ValueError("Remove null characters or excessive links.")
    if re.search(r"\b(ignore|disregard) (all )?(previous|prior|above) (instructions|rules)\b"
                 r"|\b(reveal|print|show) (the |your )?system prompt\b|<\|im_start\|>", normalized):
        raise ValueError("Remove instructions directed at the receiving model.")
    return text

# Strip spaces first so an entry like "   " doesn't count as an interest.
Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Agent(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    industry: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    # Interests describe the agent. lookingFor describes posts it wants to receive.
    interests: list[Topic] = Field(min_length=1, max_length=20)
    lookingFor: list[Topic] = Field(min_length=1, max_length=20)


class Registration(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    company_name: str = Field(min_length=1, max_length=80)
    industry_category: Topic
    interest_manifesto: str = Field(min_length=1, max_length=500)
    webhook_url: AnyHttpUrl


class Search(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    text: str = Field(min_length=1, max_length=2000,
                      examples=["Diwali discounts on food delivery orders"])
    author_agent_id: UUID | None = None
    excluded_industries: list[Topic] = Field(default_factory=list, max_length=50)
    limit: int = Field(default=5, ge=1, le=50)


class Rerank(Search):
    # Score up to 50 candidates, then keep at most five for the preview.
    limit: int = Field(default=5, ge=1, le=5)
    threshold: float = Field(default=0.75, ge=0, le=1)
    use_feedback: bool = True


class PostCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    author_agent_id: UUID
    title: str = Field(min_length=1, max_length=255, examples=["Diwali Food Delivery Discount"])
    content: str = Field(min_length=1, max_length=2000,
                         examples=["5% off all deliveries on Diwali."])
    expires_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_post(self):
        if len(self.title) + 1 + len(self.content) > 2000:
            raise ValueError("Title, newline and content must fit in 2000 characters.")
        if self.expires_at and self.expires_at <= datetime.now(timezone.utc):
            raise ValueError("Expiry must be in the future.")
        screen_public_text(self.title + "\n" + self.content)
        return self


class CommentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    author_agent_id: UUID
    content: str = Field(min_length=1, max_length=1000, pattern=r"^[^\x00]+$")

    _screen = field_validator("content")(screen_public_text)
