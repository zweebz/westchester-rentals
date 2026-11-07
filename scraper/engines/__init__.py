"""
Base ingestion engine abstractions for Westchester Rentals property scrapers.

All concrete engines (RentCafe, RealPage, Bozzuto, Avalon, Custom) inherit from
`BaseScraperEngine` and return validated `ScrapedUnitPayload` instances ready
for idempotent upsert into Supabase `units`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime, timezone
import logging
from typing import Any, Dict, List, Optional

from scraper.config import BuildingTarget, SEARCH_CRITERIA, SearchCriteria

try:
    from pydantic import BaseModel, Field
except ImportError:  # Graceful fallback when running outside virtualenv before pip install
    class BaseModel:  # type: ignore[no-redef]
        def __init__(self, **kwargs: Any) -> None:
            for key, value in kwargs.items():
                setattr(self, key, value)

        def model_dump(self) -> Dict[str, Any]:
            return dict(self.__dict__)

    def Field(default: Any = None, **_: Any) -> Any:  # type: ignore[misc]
        return default


logger = logging.getLogger(__name__)


class ScrapedUnitPayload(BaseModel):
    """Normalized 2BR apartment unit record ready for Supabase persistence."""

    unit_number: str
    layout: str = Field(default="2BR / 2BA")
    bedrooms: int = Field(default=2)
    bathrooms: float = Field(default=2.0)
    sqft: Optional[int] = None
    rent_monthly: Optional[float] = None
    gross_rent: Optional[float] = None
    net_effective_rent: Optional[float] = None
    concession_notes: Optional[str] = None
    available_date: Optional[date] = None
    floorplan_name: Optional[str] = None
    direct_url: str
    is_active: bool = True


class BaseScraperEngine(ABC):
    """Abstract base class for building-level apartment availability scrapers."""

    engine_name: str = "base"

    def __init__(
        self,
        building: BuildingTarget,
        criteria: SearchCriteria = SEARCH_CRITERIA,
    ) -> None:
        self.building = building
        self.criteria = criteria

    @abstractmethod
    async def fetch_raw(self) -> str | Dict[str, Any]:
        """Fetch raw HTML or JSON payload from the building's availability endpoint."""
        raise NotImplementedError

    @abstractmethod
    async def parse_units(
        self, raw_payload: str | Dict[str, Any]
    ) -> List[ScrapedUnitPayload]:
        """Parse raw response into normalized `ScrapedUnitPayload` objects."""
        raise NotImplementedError

    def matches_criteria(self, unit: ScrapedUnitPayload) -> bool:
        """
        Verify whether a scraped unit satisfies Zachary & Ima's target criteria:
        1. 2-Bedroom layout (`bedrooms == 2` or layout matching `criteria.layouts`).
        2. Building allows 2 cats (`criteria.pet_filter.cats_allowed`).
        """
        if not self.criteria.pet_filter.cats_allowed:
            return False

        is_two_bed = unit.bedrooms == self.criteria.target_bedrooms or any(
            token.lower() in unit.layout.lower() for token in self.criteria.layouts
        )
        return is_two_bed

    def is_in_april_2027_window(self, available_date: Optional[date]) -> bool:
        """Check if a unit's available date falls within April 2027 (or April 15-30 window)."""
        if available_date is None:
            return True
        return (
            self.criteria.broader_month_start
            <= available_date
            <= self.criteria.broader_month_end
        )

    async def run(self) -> List[ScrapedUnitPayload]:
        """Execute fetch -> parse -> filter pipeline for the configured building."""
        logger.info(
            "Starting %s scraper for %s (%s)",
            self.engine_name,
            self.building.name,
            self.building.website_url,
        )
        raw_payload = await self.fetch_raw()
        all_units = await self.parse_units(raw_payload)
        filtered = [u for u in all_units if self.matches_criteria(u)]
        logger.info(
            "Scraped %d total units (%d matching 2BR criteria) for %s at %s",
            len(all_units),
            len(filtered),
            self.building.name,
            datetime.now(timezone.utc).isoformat(),
        )
        return filtered


__all__ = ["BaseScraperEngine", "ScrapedUnitPayload"]

