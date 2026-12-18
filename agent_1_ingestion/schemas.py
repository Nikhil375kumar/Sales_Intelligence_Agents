import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, AfterValidator

ShortValue = Annotated[str, Field(max_length=120)]


def _validate_labels(value: str) -> str:
    """Limit individual labels while preserving the original multi-value field."""
    if any(len(label.strip()) > 120 for label in re.split(r"[,;\n]", value)):
        from pydantic_core import PydanticCustomError

        raise PydanticCustomError(
            "label_too_long", "Each label must be at most 120 characters"
        )
    return value


Labels = Annotated[str, AfterValidator(_validate_labels)]


class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: ShortValue
    industry: Labels
    solution_area: Labels
    persona: Labels
    asset_purpose: ShortValue
    customer: ShortValue
    business_problem: str
    outcomes: str
    technology: str
    frameworks: Labels
    apis: Labels
    databases: Labels
    deployability: ShortValue
    language: Labels
    version: ShortValue


class Draft(BaseModel):
    common: dict
    business_context: dict
    asset_specific: dict
    evidence: dict[str, str]
    signals: dict
    links: list[dict]
