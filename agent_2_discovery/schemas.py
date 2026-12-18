from typing import Literal

from pydantic import BaseModel, ConfigDict


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: str
    industry: str
    persona: str
    region: str
    solution_area: str
    required_type: Literal["", "deck", "pdf", "repo"]
    required_purpose: str
