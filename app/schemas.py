"""Pydantic models used by HTTP endpoints."""
from pydantic import BaseModel, Field


class PageChange(BaseModel):
    page: int = Field(ge=1, description="One-based PDF page number")
