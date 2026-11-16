"""
Google Routes API (v2 computeRoutes) integration for transit and walk commutes.

Queries Google Routes API v2 endpoint:
- POST https://routes.googleapis.com/directions/v2:computeRoutes

Computes door-to-door morning commute times for target luxury buildings:
1. Transit to Zachary's office: 230 Park Ave S, New York, NY 10003 (8:00 AM NY time)
2. Transit to Ima's office: 30 Hudson Yards, New York, NY 10001 (8:00 AM NY time)
3. Pedestrian walking route to the building's Metro-North train station

Results are cached in Firestore on `buildings/{slug}` with a 30-day TTL to minimize API calls.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import logging
import os
from typing import Any, Dict, Optional, Tuple

from dotenv import load_dotenv
import httpx

# Ensure environment variables from .env.local and .env are loaded
load_dotenv(".env.local")
load_dotenv()

from scraper.config import BuildingTarget

logger = logging.getLogger("scraper.routes")

ROUTES_API_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
ROUTES_FIELD_MASK = "routes.duration,routes.distanceMeters"

DEST_230_PARK_AVE_S = "230 Park Ave S, New York, NY 10003"
DEST_30_HUDSON_YARDS = "30 Hudson Yards, New York, NY 10001"

METRO_NORTH_STATION_DESTINATIONS: Dict[str, str] = {
    "New Rochelle": "New Rochelle Station, New Rochelle, NY",
    "White Plains": "White Plains Station, White Plains, NY",
    "Yonkers": "Yonkers Station, Yonkers, NY",
    "Harrison": "Harrison Station, Harrison, NY",
    "Mamaroneck": "Mamaroneck Station, Mamaroneck, NY",
}

CACHE_MAX_DAYS = 30


@dataclass
class BuildingCommute:
    """Normalized transit and walking commute times for a luxury building."""

    commute_230_park_minutes: Optional[int]
    commute_hudson_yards_minutes: Optional[int]
    station_walk_minutes: Optional[int]
    station_walk_meters: Optional[int]
    updated_at: Optional[str] = None


def get_ny_timezone(for_date: Optional[date] = None) -> timezone:
    """
    Return America/New_York timezone or fallback US Eastern offset.
    Supports systems without tzdata installed via standard Daylight Saving Time calculation.
    """
    try:
        import zoneinfo

        return zoneinfo.ZoneInfo("America/New_York")
    except Exception:
        if for_date is None:
            for_date = datetime.now(timezone.utc).date()
        # Fallback US DST: 2nd Sunday in March to 1st Sunday in November
        year = for_date.year
        mar1 = date(year, 3, 1)
        mar_second_sun = date(year, 3, 1 + (6 - mar1.weekday()) % 7 + 7)
        nov1 = date(year, 11, 1)
        nov_first_sun = date(year, 11, 1 + (6 - nov1.weekday()) % 7)
        if mar_second_sun <= for_date < nov_first_sun:
            return timezone(timedelta(hours=-4))  # EDT
        return timezone(timedelta(hours=-5))  # EST


def get_next_weekday_8am_iso(reference_dt: Optional[datetime] = None) -> str:
    """
    Compute RFC3339 UTC timestamp for the next weekday at 8:00 AM America/New_York.
    Advances to tomorrow if today is past 8:00 AM (or within 30 minutes of 8:00 AM),
    and advances over weekends so departure is strictly Monday through Friday.
    """
    ny_tz = get_ny_timezone()
    if reference_dt is None:
        now_dt = datetime.now(ny_tz)
    elif reference_dt.tzinfo is None:
        now_dt = reference_dt.replace(tzinfo=ny_tz)
    else:
        now_dt = reference_dt.astimezone(ny_tz)

    candidate = now_dt.replace(hour=8, minute=0, second=0, microsecond=0)
    if candidate <= now_dt + timedelta(minutes=30):
        candidate += timedelta(days=1)

    while candidate.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
        candidate += timedelta(days=1)

    utc_dt = candidate.astimezone(timezone.utc)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_duration_to_minutes(raw_duration: Optional[str]) -> Optional[int]:
    """Parse protobuf duration string like '3630s' into rounded integer minutes."""
    if not raw_duration or not isinstance(raw_duration, str):
        return None
    cleaned = raw_duration.strip().rstrip("s")
    try:
        return int(round(float(cleaned) / 60.0))
    except (ValueError, TypeError):
        return None


def parse_distance_meters(raw_meters: Any) -> Optional[int]:
    """Parse distance meters to integer."""
    if raw_meters is None:
        return None
    try:
        return int(round(float(raw_meters)))
    except (ValueError, TypeError):
        return None


def is_commute_cache_valid(
    updated_at_str: Optional[str], max_days: int = CACHE_MAX_DAYS
) -> bool:
    """Check if commute cache is less than max_days old."""
    if not updated_at_str or not isinstance(updated_at_str, str):
        return False
    try:
        updated_dt = datetime.fromisoformat(updated_at_str.replace("Z", "+00:00"))
        if updated_dt.tzinfo is None:
            updated_dt = updated_dt.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - updated_dt
        return age < timedelta(days=max_days)
    except Exception:
        return False


def get_station_destination(building: BuildingTarget) -> str:
    """Resolve disambiguated destination query for the building's Metro-North station."""
    if building.station in METRO_NORTH_STATION_DESTINATIONS:
        return METRO_NORTH_STATION_DESTINATIONS[building.station]
    return f"{building.station} Station, {building.city}, NY"


class GoogleRoutesClient:
    """
    Client for Google Routes API v2 computeRoutes.
    Computes public transit and walking routes with field masking.
    """

    def __init__(self, api_key: Optional[str] = None, timeout: float = 10.0) -> None:
        if api_key is not None:
            self.api_key = api_key.strip() if isinstance(api_key, str) else api_key
        else:
            env_key = os.getenv("GOOGLE_PLACES_API_KEY")
            self.api_key = env_key.strip() if env_key else ""
        self.timeout = timeout

    async def compute_transit_route(
        self,
        origin_address: str,
        destination_address: str,
        departure_time_iso: str,
    ) -> Optional[int]:
        """Compute public transit duration in minutes at departure_time_iso."""
        if not self.api_key:
            logger.warning(
                "GOOGLE_PLACES_API_KEY is not configured. Skipping transit route to %s.",
                destination_address,
            )
            return None

        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": ROUTES_FIELD_MASK,
        }
        payload = {
            "origin": {"address": origin_address},
            "destination": {"address": destination_address},
            "travelMode": "TRANSIT",
            "departureTime": departure_time_iso,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(ROUTES_API_URL, headers=headers, json=payload)
                if resp.status_code != 200:
                    logger.warning(
                        "Google Routes API HTTP %d for transit from '%s' to '%s': %s",
                        resp.status_code,
                        origin_address,
                        destination_address,
                        resp.text[:200],
                    )
                    return None
                data = resp.json()
                routes = data.get("routes")
                if not routes or not isinstance(routes, list):
                    logger.info(
                        "No transit route found from '%s' to '%s'",
                        origin_address,
                        destination_address,
                    )
                    return None
                return parse_duration_to_minutes(routes[0].get("duration"))
        except Exception as exc:
            logger.warning(
                "Google Routes transit call failed for '%s' -> '%s': %s",
                origin_address,
                destination_address,
                exc,
            )
            return None

    async def compute_walking_route(
        self,
        origin_address: str,
        destination_address: str,
    ) -> Tuple[Optional[int], Optional[int]]:
        """Compute walking route duration in minutes and distance in meters."""
        if not self.api_key:
            logger.warning(
                "GOOGLE_PLACES_API_KEY is not configured. Skipping walking route to %s.",
                destination_address,
            )
            return None, None

        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": ROUTES_FIELD_MASK,
        }
        payload = {
            "origin": {"address": origin_address},
            "destination": {"address": destination_address},
            "travelMode": "WALK",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(ROUTES_API_URL, headers=headers, json=payload)
                if resp.status_code != 200:
                    logger.warning(
                        "Google Routes API HTTP %d for walking from '%s' to '%s': %s",
                        resp.status_code,
                        origin_address,
                        destination_address,
                        resp.text[:200],
                    )
                    return None, None
                data = resp.json()
                routes = data.get("routes")
                if not routes or not isinstance(routes, list):
                    logger.info(
                        "No walking route found from '%s' to '%s'",
                        origin_address,
                        destination_address,
                    )
                    return None, None
                dur = parse_duration_to_minutes(routes[0].get("duration"))
                dist = parse_distance_meters(routes[0].get("distanceMeters"))
                return dur, dist
        except Exception as exc:
            logger.warning(
                "Google Routes walk call failed for '%s' -> '%s': %s",
                origin_address,
                destination_address,
                exc,
            )
            return None, None

    async def compute_building_commutes(
        self, building: BuildingTarget
    ) -> BuildingCommute:
        """Compute all three routes concurrently for a single building."""
        origin_address = (
            building.address.strip()
            if building.address and building.address.strip()
            else f"{building.name}, {building.city}, NY"
        )
        dep_time = get_next_weekday_8am_iso()
        station_dest = get_station_destination(building)

        task_230 = self.compute_transit_route(
            origin_address, DEST_230_PARK_AVE_S, dep_time
        )
        task_hy = self.compute_transit_route(
            origin_address, DEST_30_HUDSON_YARDS, dep_time
        )
        task_walk = self.compute_walking_route(origin_address, station_dest)

        res_230, res_hy, (res_walk_min, res_walk_m) = await asyncio.gather(
            task_230, task_hy, task_walk
        )

        now_iso = datetime.now(timezone.utc).isoformat()
        return BuildingCommute(
            commute_230_park_minutes=res_230,
            commute_hudson_yards_minutes=res_hy,
            station_walk_minutes=res_walk_min,
            station_walk_meters=res_walk_m,
            updated_at=now_iso,
        )


async def enrich_building_routes(
    building: BuildingTarget,
    db: Any,
    client: GoogleRoutesClient,
    dry_run: bool = False,
    force: bool = False,
) -> Optional[BuildingCommute]:
    """
    Enrich building with transit and walking routes, enforcing 30-day cache.
    In dry-run mode, logs results without writing to Firestore.
    Never raises an unhandled exception — logs warnings on error.
    """
    # 1. Check 30-Day Firestore Cache
    if db is not None and not force:
        try:
            doc_ref = db.collection("buildings").document(building.slug)
            snapshot = doc_ref.get()
            if snapshot.exists:
                data = snapshot.to_dict() or {}
                cached_updated_at = data.get("commute_updated_at")
                if is_commute_cache_valid(cached_updated_at):
                    logger.info(
                        "Using cached Google Routes for %s (last updated %s)",
                        building.name,
                        cached_updated_at,
                    )
                    return BuildingCommute(
                        commute_230_park_minutes=data.get("commute_230_park_minutes"),
                        commute_hudson_yards_minutes=data.get(
                            "commute_hudson_yards_minutes"
                        ),
                        station_walk_minutes=data.get("station_walk_minutes"),
                        station_walk_meters=data.get("station_walk_meters"),
                        updated_at=cached_updated_at,
                    )
        except Exception as exc:
            logger.warning(
                "Failed reading cached routes from Firestore for %s: %s",
                building.name,
                exc,
            )

    # 2. Compute Routes via Google Routes API
    try:
        commute = await client.compute_building_commutes(building)
    except Exception as exc:
        logger.warning(
            "Routes computation error for %s: %s",
            building.name,
            exc,
        )
        return None

    # 3. Dry-Run Handling
    if dry_run or db is None:
        logger.info(
            "[DRY-RUN] Computed Routes for %s: 230 Park=%s min, Hudson Yards=%s min, Station Walk=%s min (%s m)",
            building.name,
            commute.commute_230_park_minutes,
            commute.commute_hudson_yards_minutes,
            commute.station_walk_minutes,
            commute.station_walk_meters,
        )
        return commute

    # 4. Production Mode: Persist commute fields to Firestore
    try:
        now_iso = commute.updated_at or datetime.now(timezone.utc).isoformat()
        payload = {
            "commute_230_park_minutes": commute.commute_230_park_minutes,
            "commute_hudson_yards_minutes": commute.commute_hudson_yards_minutes,
            "station_walk_minutes": commute.station_walk_minutes,
            "station_walk_meters": commute.station_walk_meters,
            "commute_updated_at": now_iso,
        }
        # Critical Firestore rule: merge=True, never overwrite reviews or evaluations
        db.collection("buildings").document(building.slug).set(payload, merge=True)
        logger.info(
            "Updated Routes in Firestore for %s: 230 Park=%s min, Hudson Yards=%s min, Station Walk=%s min (%s m)",
            building.name,
            commute.commute_230_park_minutes,
            commute.commute_hudson_yards_minutes,
            commute.station_walk_minutes,
            commute.station_walk_meters,
        )
    except Exception as exc:
        logger.warning(
            "Failed updating Routes in Firestore for %s: %s",
            building.name,
            exc,
        )

    return commute
