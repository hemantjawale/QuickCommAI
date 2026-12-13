"""The rules every agent profile must follow before we save it."""

from typing import Annotated
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, StringConstraints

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
