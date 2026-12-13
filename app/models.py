"""The rules every agent profile must follow before we save it."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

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

    def document(self):
        # MongoDB guarantees that each _id is unique. "PhonePe" and "phonepe"
        # share the same key, but the original spelling stays in the name field.
        return {"_id": self.name.casefold(), **self.model_dump()}
