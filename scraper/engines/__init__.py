"""
Base ingestion engine abstractions for Westchester Rentals property scrapers.

All concrete engines (RentCafe, RealPage, Bozzuto, Avalon, Custom) inherit from
`BaseScraperEngine` and upsert normalized `ScrapedUnitPayload` records into
Google Cloud Firestore (`units/{building_slug}_{unit_number}`) using
`firebase_admin`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime, timezone
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import firebase_admin
from firebase_admin import credentials, firestore
from pydantic import BaseModel, Field

from scraper.config import BuildingTarget, SEARCH_CRITERIA, SearchCriteria

logger = logging.getLogger(__name__)

SERVICE_ACCOUNT_PATH = "scraper/serviceAccountKey.json"


def get_firestore_client(
    cert_path: str = SERVICE_ACCOUNT_PATH,
) -> Any:
    """
    Authenticate with Google Cloud Firestore using
    `firebase_admin.credentials.Certificate('scraper/serviceAccountKey.json')`.
    """
    if not firebase_admin._apps:
        resolved_path = Path(cert_path)
        if not resolved_path.exists():
            # Fallback relative to repository root if invoked from inside scraper/
            alt_path = Path(__file__).resolve().parents[1] / "serviceAccountKey.json"
            if alt_path.exists():
                resolved_path = alt_path

        cred = credentials.Certificate(str(resolved_path))
        firebase_admin.initialize_app(cred)

    return firestore.client()


class ScrapedUnitPayload(BaseModel):
    """
    Normalized 2BR apartment unit record ready for Firestore persistence.
    Deliberately omits `evaluations` so `merge=True` upserts never overwrite
    Zach or Ima's reviews.
    """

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
        service_account_path: str = SERVICE_ACCOUNT_PATH,
    ) -> None:
        self.building = building
        self.criteria = criteria
        self.service_account_path = service_account_path
        self._db: Any = None

    @property
    def db(self) -> Any:
        """Lazy-loaded Firestore client authenticated via `scraper/serviceAccountKey.json`."""
        if self._db is None:
            self._db = get_firestore_client(self.service_account_path)
        return self._db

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

    def build_firestore_unit_payload(
        self, unit: ScrapedUnitPayload
    ) -> Dict[str, Any]:
        """
        Build the dictionary payload for Firestore upsert.
        IMPORTANT: Completely omits the `evaluations` key so `set(data, merge=True)`
        never overwrites existing reviews from Zach or Ima.
        """
        doc_id = f"{self.building.slug}_{unit.unit_number}"
        raw = unit.model_dump()
        raw.pop("evaluations", None)

        if isinstance(raw.get("available_date"), date):
            raw["available_date"] = raw["available_date"].isoformat()

        data: Dict[str, Any] = {
            "id": doc_id,
            "building_slug": self.building.slug,
            **raw,
            "last_seen_at": datetime.now(timezone.utc).isoformat(),
        }
        # Guarantee `evaluations` is never present in scraper upsert payload
        data.pop("evaluations", None)
        return data

    def upsert_units(self, units: List[ScrapedUnitPayload]) -> int:
        """
        Upsert scraped units into Firestore `units` collection using deterministic
        ID `{building_slug}_{unit_number}` and `merge=True`.
        """
        upserted_count = 0
        for unit in units:
            doc_id = f"{self.building.slug}_{unit.unit_number}"
            data = self.build_firestore_unit_payload(unit)
            self.db.collection("units").document(doc_id).set(data, merge=True)
            upserted_count += 1
        return upserted_count

    async def run(self, persist: bool = True) -> List[ScrapedUnitPayload]:
        """Execute fetch -> parse -> filter -> Firestore upsert pipeline."""
        logger.info(
            "Starting %s scraper for %s (%s)",
            self.engine_name,
            self.building.name,
            self.building.website_url,
        )
        raw_payload = await self.fetch_raw()
        all_units = await self.parse_units(raw_payload)
        filtered = [u for u in all_units if self.matches_criteria(u)]

        if persist and filtered:
            self.upsert_units(filtered)

        logger.info(
            "Scraped %d total units (%d matching 2BR criteria) for %s at %s",
            len(all_units),
            len(filtered),
            self.building.name,
            datetime.now(timezone.utc).isoformat(),
        )
        return filtered


__all__ = ["BaseScraperEngine", "ScrapedUnitPayload", "get_firestore_client"]
