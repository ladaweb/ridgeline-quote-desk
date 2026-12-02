"""Output models for a drafted RFQ. They deliberately hold no prices."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

MatchMethod = Literal["ridgeline_part_number", "cross_reference", "description", "llm"]


class LineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")  # rejects stray fields such as prices

    line: int
    as_written: str = Field(min_length=1)
    quantity: Optional[int] = None
    unit: Optional[str] = None
    ridgeline_part_number: Optional[str] = None
    match_method: Optional[MatchMethod] = None
    confidence: float = Field(ge=0, le=1)
    needs_review: bool
    flags: list[str] = Field(default_factory=list)
    note: Optional[str] = None


class RFQDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rfq_id: str
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    lines: list[LineItem] = Field(min_length=1)
    non_item_rows: list[str] = Field(default_factory=list)
