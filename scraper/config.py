"""
Configuration & Target Building Registry for Westchester Rentals Scraper.

Defines the search criteria for Zachary & Ima's apartment hunt:
- Layouts: ['2 Bedroom', '2BR']
- Target move-in window: April 2027 (specifically April 15 - April 30, 2027)
- Pet filter: Cat-friendly (2 cats allowed)
- Target luxury properties across Westchester County (persisted in Google Cloud Firestore)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import json
from pathlib import Path
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel

ScraperEngineType = Literal["rentcafe", "realpage", "bozzuto", "avalon", "custom"]
WestchesterCity = Literal[
    "New Rochelle",
    "White Plains",
    "Yonkers",
    "Mount Vernon",
    "Mamaroneck",
    "Harrison",
    "Port Chester",
    "Pelham",
]
MetroNorthLine = Literal["New Haven Line", "Harlem Line", "Hudson Line"]


@dataclass(frozen=True)
class PetFilter:
    """Cat-friendly requirements for Zachary & Ima (2 cats)."""

    cats_allowed: bool = True
    min_cats_allowed: int = 2
    required_policy_label: str = "Cats allowed (up to 2 cats)"


@dataclass(frozen=True)
class SearchCriteria:
    """Target apartment criteria for the April 2027 move-in window."""

    layouts: List[str] = field(
        default_factory=lambda: ["2 Bedroom", "2BR", "2BR / 2BA", "2BR / 1BA"]
    )
    target_bedrooms: int = 2
    target_move_in_month: str = "2027-04"
    move_in_window_start: date = date(2027, 4, 15)
    move_in_window_end: date = date(2027, 4, 30)
    broader_month_start: date = date(2027, 4, 1)
    broader_month_end: date = date(2027, 4, 30)
    pet_filter: PetFilter = field(default_factory=PetFilter)


@dataclass(frozen=True)
class BuildingTarget:
    """Metadata and scraping configuration for a tracked luxury building."""

    name: str
    slug: str
    city: WestchesterCity
    address: str
    station: str
    line: MetroNorthLine
    walk_time_minutes: int
    peak_commute_minutes: int
    website_url: str
    scraper_engine: ScraperEngineType
    pet_policy: str = "Cats allowed (up to 2 cats)"
    parking_monthly_fee: float | None = None
    amenity_fee_annual: float | None = None
    sightmap_embed_id: Optional[str] = None


SEARCH_CRITERIA = SearchCriteria()

ALERT_RECIPIENTS: List[str] = [
    "zachary.zweibel@gmail.com",
    # "iottoduring@gmail.com",  # Temporarily commented out
]

NEW_ROCHELLE_TARGET_SLUGS: List[str] = [
    "360-huguenot",
    "the-millennia",
    "stella-new-rochelle",
    "one-clinton-park",
    "two-clinton-park",
    "3thirty3",
    "encore-new-rochelle",
    "the-alary",
    "modera-new-rochelle",
    "allen-modern",
    "the-rockwell",
    "the-illustrator",
    "the-huguenot",
    "the-standard-new-rochelle",
    "skyline-new-rochelle",
    "shearwood-station",
]

SHARED_BUILDINGS_PATH: Path = (
    Path(__file__).resolve().parents[1] / "shared" / "buildings.json"
)


class _BuildingRecord(BaseModel):
    """Pydantic schema validating entries in `shared/buildings.json`."""

    name: str
    slug: str
    city: WestchesterCity
    address: str
    station: str
    line: MetroNorthLine
    walk_time_minutes: int
    peak_commute_minutes: int
    website_url: str
    scraper_engine: ScraperEngineType
    pet_policy: str = "Cats allowed (up to 2 cats)"
    parking_monthly_fee: float | None = None
    amenity_fee_annual: float | None = None
    sightmap_embed_id: Optional[str] = None


def load_target_buildings(
    json_path: Path = SHARED_BUILDINGS_PATH,
) -> Dict[str, BuildingTarget]:
    """
    Load and validate target buildings from `shared/buildings.json`.

    Resolved relative to the repository root so it works regardless of the
    caller's current working directory.
    """
    if not json_path.exists():
        raise FileNotFoundError(
            f"Shared building metadata file not found at {json_path}"
        )

    raw_data = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, list) or len(raw_data) == 0:
        raise ValueError(
            f"Expected a non-empty JSON array in {json_path}, got {type(raw_data).__name__}"
        )

    buildings: Dict[str, BuildingTarget] = {}
    for item in raw_data:
        # Exclude read-only baseline comparison properties (e.g., Shanti Tower LIC)
        # so the scraper pipeline never attempts to crawl or deactivate baseline units.
        if isinstance(item, dict) and item.get("is_baseline") is True:
            continue
        record = _BuildingRecord.model_validate(item)
        if record.slug in buildings:
            raise ValueError(
                f"Duplicate building slug {record.slug!r} in {json_path}"
            )
        buildings[record.slug] = BuildingTarget(**record.model_dump())

    return buildings


TARGET_BUILDINGS: Dict[str, BuildingTarget] = load_target_buildings()
