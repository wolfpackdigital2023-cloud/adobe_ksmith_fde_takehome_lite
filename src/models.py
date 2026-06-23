from __future__ import annotations
from pathlib import Path
from typing import Any
import re

import yaml
from pydantic import BaseModel, field_validator


class LocalizedMessage(BaseModel):
    locale: str
    message: str


class Product(BaseModel):
    name: str
    description: str = ""


class Brief(BaseModel):
    campaign: str
    target_region: str
    target_audience: str
    campaign_message: str
    products: list[Product]
    localized_messages: list[LocalizedMessage] = []
    prohibited_words: list[str] = []
    brand_colors: list[str] = []  # hex strings e.g. "#FF0000"

    @field_validator("products")
    @classmethod
    def at_least_two(cls, v: list[Product]) -> list[Product]:
        if len(v) < 2:
            raise ValueError("Brief must include at least 2 products")
        return v

    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", self.campaign.lower()).strip("-")


def load_brief(path: str | Path) -> Brief:
    with open(path) as f:
        data = yaml.safe_load(f)
    return Brief(**data)
