"""Pipeline card tags: tier, town, buyer type — CSV import and normalization."""

from __future__ import annotations

import re

from shared.prospect_schema import LEAD_TIERS, normalize_header

TAG_TIER = "tier"
TAG_TOWN = "town"
TAG_BUYER_TYPE = "buyer_type"

PROSPECT_TAG_TYPES = (
    {"key": TAG_TIER, "label": "Tier", "field": "lead_tier"},
    {"key": TAG_TOWN, "label": "Town", "field": "town"},
    {"key": TAG_BUYER_TYPE, "label": "Buyer type", "field": "buyer_type"},
)

TAG_FIELD_BY_TYPE = {item["key"]: item["field"] for item in PROSPECT_TAG_TYPES}

SAMPLE_TOWNS = (
    "Suffield",
    "Enfield",
    "Windsor",
    "Agawam",
    "Springfield",
    "Hartford",
    "Westfield",
    "Longmeadow",
)

BUYER_TYPE_OPTIONS = (
    {"key": "owner_builder", "label": "Owner-builder"},
    {"key": "pm", "label": "PM"},
    {"key": "super", "label": "Super"},
    {"key": "estimator", "label": "Estimator"},
)

_BUYER_KEYS = {item["key"] for item in BUYER_TYPE_OPTIONS}

_BUYER_ALIASES = {
    "ownerbuilder": "owner_builder",
    "ownerbuild": "owner_builder",
    "owner": "owner_builder",
    "generalcontractor": "owner_builder",
    "gc": "owner_builder",
    "pm": "pm",
    "projectmanager": "pm",
    "super": "super",
    "superintendent": "super",
    "estimator": "estimator",
}

_CATEGORY_HEADERS = {
    "tier": "lead_tier",
    "leadtier": "lead_tier",
    "town": "town",
    "leadtown": "town",
    "buyertype": "buyer_type",
    "buyer": "buyer_type",
    "role": "buyer_type",
}


def map_tag_csv_header(label: str) -> str | None:
    """Map a CSV column header to a tag storage field when it names a tag category."""
    return _CATEGORY_HEADERS.get(normalize_header(label))


def normalize_tier_value(raw) -> str:
    text = str(raw or "").strip().upper()
    return text if text in LEAD_TIERS else "C"


def normalize_town_value(raw) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).title()


def normalize_buyer_type_value(raw) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    folded = normalize_header(text).replace("_", "")
    if folded in _BUYER_ALIASES:
        return _BUYER_ALIASES[folded]
    key = normalize_header(text).replace("-", "_")
    if key in _BUYER_KEYS:
        return key
    return ""


def buyer_type_label(key: str) -> str:
    k = str(key or "").strip()
    for item in BUYER_TYPE_OPTIONS:
        if item["key"] == k:
            return item["label"]
    return k.replace("_", " ").title() if k else ""


def tag_defaults_for_blank_lead() -> dict:
    return {"lead_tier": "C", "town": "", "buyer_type": ""}


def apply_tag_field(lead: dict, field: str, value) -> None:
    if field == "lead_tier":
        lead["lead_tier"] = normalize_tier_value(value)
    elif field == "town":
        lead["town"] = normalize_town_value(value)
    elif field == "buyer_type":
        lead["buyer_type"] = normalize_buyer_type_value(value)