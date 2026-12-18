"""Validated decisions from an authenticated reviewer."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Link(BaseModel):
    source: str
    relation: Literal[
        "REFERENCES",
        "CASE_STUDY_OF",
        "IMPLEMENTS",
        "VARIANT_OF",
        "SUPERSEDES",
        "PRECEDES",
        "DUPLICATE_OF",
    ]
    target: str


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["approve", "reject"]
    common: dict
    business_context: dict[str, str]
    asset_specific: dict
    links: list[Link] = Field(default_factory=list)
