"""Pydantic models for the planner's structured output (Claude `output_format`,
Gemini `response_json_schema`, OpenAI `response_format`).

Kept deliberately simple (no min/max, no regex): structured outputs do not
support every JSON-schema keyword. Values are cleaned after parsing in
planner.services.clean_draft.
"""
from typing import List, Literal, Union, Any, Optional

from pydantic import BaseModel, field_validator


class Stop(BaseModel):
    time: str
    name: str
    type: str
    description: str
    address: str
    estimated_time: str
    cost: Union[int, str] = 0
    booking_url: str = ""
    # Extra fields some models might return
    estimated_cost_per_person: Union[int, str, None] = None

    @field_validator("cost", mode="before")
    @classmethod
    def parse_cost(cls, v):
        """Accept int or string; strings are parsed in clean_draft."""
        return v

    @field_validator("estimated_cost_per_person", mode="before")
    @classmethod
    def parse_estimated_cost(cls, v):
        return v


class Day(BaseModel):
    day: int
    title: str
    date: str
    stops: List[Stop]


class PlannedExpense(BaseModel):
    title: str
    category: str = "Other"
    amount: Union[int, str] = 0  # total estimated IDR for the group
    date: str = ""
    notes: str = ""


class PackingItem(BaseModel):
    name: str
    category: str = "Other"
    quantity: Union[int, str] = 1


class ChecklistItem(BaseModel):
    title: str
    description: str = ""
    category: Literal["PRE_TRIP", "DURING_TRIP", "POST_TRIP"] = "PRE_TRIP"
    priority: Literal["LOW", "MEDIUM", "HIGH"] = "MEDIUM"
    due_date: str = ""


class Draft(BaseModel):
    title: str
    destination: str = ""
    country: str = ""
    country_flag: str = ""
    description: str = ""
    start_date: str = ""
    end_date: str = ""
    travelers: int = 1
    difficulty: Union[Literal["EASY", "MODERATE", "CHALLENGING"], str] = "EASY"
    days: List[Day] = []
    expenses: List[PlannedExpense] = []
    packing_items: List[PackingItem] = []
    checklist_items: List[ChecklistItem] = []
    # Extra fields some models might return
    estimated_total_cost_per_person: Union[int, str, None] = None
    cost_note: Union[str, None] = None
    country_flag_emoji: Union[str, None] = None  # Some models might use this

    @field_validator("destination", mode="before")
    @classmethod
    def parse_destination(cls, v, info):
        # If destination is empty but country is provided, use country
        if not v and info.data.get("country"):
            return info.data.get("country")
        return v

    @field_validator("country_flag", mode="before")
    @classmethod
    def parse_country_flag(cls, v, info):
        if not v:
            # Try alternative field names
            if info.data.get("country_flag_emoji"):
                return info.data.get("country_flag_emoji")
        return v

    @field_validator("difficulty", mode="before")
    @classmethod
    def parse_difficulty(cls, v):
        if isinstance(v, str):
            return v.upper()
        return v


class PlannerResponse(BaseModel):
    reply: str
    draft: Draft
