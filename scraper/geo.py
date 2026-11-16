"""
Google Places API (New) & Street View Static Metadata integration.

Queries:
1. Places API (New) Place Details:
   - GET https://places.googleapis.com/v1/places/{place_id}
   - Header X-Goog-FieldMask: id,location
2. Places API (New) Text Search (fallback):
   - POST https://places.googleapis.com/v1/places:searchText
   - Header X-Goog-FieldMask: places.id,places.location
3. Street View Static Metadata API:
   - GET https://maps.googleapis.com/maps/api/streetview/metadata?location={lat},{lng}&key={api_key}

Caches coordinates and Street View availability permanently in Firestore on `buildings/{slug}`
to avoid redundant queries on subsequent scraper runs.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import os
from typing import Any, Dict, Optional, Tuple

from dotenv import load_dotenv
import httpx

# Ensure environment variables from .env.local and .env are loaded
load_dotenv(".env.local")
load_dotenv()

from scraper.config import BuildingTarget

logger = logging.getLogger("scraper.geo")

PLACES_DETAILS_BASE_URL = "https://places.googleapis.com/v1/places"
PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
STREET_VIEW_METADATA_URL = "https://maps.googleapis.com/maps/api/streetview/metadata"

PLACE_DETAILS_FIELD_MASK = "id,location"
TEXT_SEARCH_FIELD_MASK = "places.id,places.location"


@dataclass
class BuildingGeo:
    """Geocoded coordinates and Google Street View metadata for a building."""

    latitude: Optional[float]
    longitude: Optional[float]
    has_street_view: bool
    street_view_status: Optional[str] = None
    updated_at: Optional[str] = None


class GoogleGeoClient:
    """Client for Google Places API (New) coordinates and Street View Metadata."""

    def __init__(self, api_key: Optional[str] = None, timeout: float = 10.0) -> None:
        if api_key is not None:
            self.api_key = api_key.strip() if isinstance(api_key, str) else api_key
        else:
            env_key = os.getenv("GOOGLE_PLACES_API_KEY")
            self.api_key = env_key.strip() if env_key else ""
        self.timeout = timeout

    async def fetch_coordinates_by_place_id(
        self, place_id: str
    ) -> Tuple[Optional[float], Optional[float]]:
        """
        Fetch latitude and longitude for a Google Place ID via Places API (New) details.
        GET https://places.googleapis.com/v1/places/{place_id}
        """
        if not self.api_key:
            logger.warning(
                "GOOGLE_PLACES_API_KEY is not configured. Skipping Place Details lookup for '%s'.",
                place_id,
            )
            return None, None

        if not place_id or not place_id.strip():
            return None, None

        url = f"{PLACES_DETAILS_BASE_URL}/{place_id.strip()}"
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": PLACE_DETAILS_FIELD_MASK,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(url, headers=headers)
                if response.status_code != 200:
                    logger.warning(
                        "Places Details returned HTTP %d for place_id '%s': %s",
                        response.status_code,
                        place_id,
                        response.text[:200],
                    )
                    return None, None

                data = response.json()
                location = data.get("location")
                if isinstance(location, dict):
                    lat = location.get("latitude")
                    lng = location.get("longitude")
                    if lat is not None and lng is not None:
                        return float(lat), float(lng)

                logger.warning(
                    "Location missing in Places Details response for place_id '%s'",
                    place_id,
                )
                return None, None
        except Exception as exc:
            logger.warning(
                "Network or parsing error fetching coordinates for place_id '%s': %s",
                place_id,
                exc,
            )
            return None, None

    async def fetch_coordinates_by_text_search(
        self, query: str
    ) -> Tuple[Optional[float], Optional[float]]:
        """
        Fallback search for coordinates via Places API (New) Text Search.
        POST https://places.googleapis.com/v1/places:searchText
        """
        if not self.api_key:
            logger.warning(
                "GOOGLE_PLACES_API_KEY is not configured. Skipping Text Search for '%s'.",
                query,
            )
            return None, None

        if not query or not query.strip():
            return None, None

        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": TEXT_SEARCH_FIELD_MASK,
        }
        payload = {"textQuery": query.strip()}

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    PLACES_TEXT_SEARCH_URL,
                    headers=headers,
                    json=payload,
                )
                if response.status_code != 200:
                    logger.warning(
                        "Places Text Search returned HTTP %d for query '%s': %s",
                        response.status_code,
                        query,
                        response.text[:200],
                    )
                    return None, None

                data = response.json()
                places = data.get("places")
                if isinstance(places, list) and len(places) > 0:
                    first_place = places[0]
                    location = first_place.get("location")
                    if isinstance(location, dict):
                        lat = location.get("latitude")
                        lng = location.get("longitude")
                        if lat is not None and lng is not None:
                            return float(lat), float(lng)

                logger.warning(
                    "No places or location found in Text Search for query '%s'",
                    query,
                )
                return None, None
        except Exception as exc:
            logger.warning(
                "Network or parsing error in Places Text Search for '%s': %s",
                query,
                exc,
            )
            return None, None

    async def check_street_view_metadata(
        self, lat: float, lng: float
    ) -> Tuple[bool, str]:
        """
        Verify Street View imagery availability using the Street View Metadata endpoint.
        GET https://maps.googleapis.com/maps/api/streetview/metadata?location={lat},{lng}&key={api_key}

        Returns:
            (True, "OK") if imagery exists.
            (False, "REQUEST_DENIED") if Street View Static API is not activated.
            (False, "ZERO_RESULTS" | "NOT_FOUND") if no imagery found.
            (False, "ERROR") on failure.
        """
        if not self.api_key:
            logger.warning(
                "GOOGLE_PLACES_API_KEY is not configured. Skipping Street View metadata check."
            )
            return False, "NO_API_KEY"

        params = {
            "location": f"{lat},{lng}",
            "key": self.api_key,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(
                    STREET_VIEW_METADATA_URL,
                    params=params,
                )
                if response.status_code != 200:
                    logger.warning(
                        "Street View metadata returned HTTP %d for (%s, %s): %s",
                        response.status_code,
                        lat,
                        lng,
                        response.text[:200],
                    )
                    return False, "ERROR"

                data = response.json()
                status = data.get("status")

                if status == "OK":
                    return True, "OK"
                elif status == "REQUEST_DENIED":
                    logger.warning(
                        "Street View Static API returned REQUEST_DENIED for location (%s, %s). "
                        "The Street View Static API is not activated in Google Cloud Console: "
                        "https://console.cloud.google.com/apis/library/street-view-image-backend.googleapis.com",
                        lat,
                        lng,
                    )
                    return False, "REQUEST_DENIED"
                elif status in ("ZERO_RESULTS", "NOT_FOUND"):
                    return False, status
                else:
                    logger.warning(
                        "Street View metadata returned unexpected status '%s' for (%s, %s)",
                        status,
                        lat,
                        lng,
                    )
                    return False, status or "ERROR"
        except Exception as exc:
            logger.warning(
                "Error checking Street View metadata for (%s, %s): %s",
                lat,
                lng,
                exc,
            )
            return False, "ERROR"

    async def get_building_geo(
        self, building: BuildingTarget, cached_place_id: Optional[str] = None
    ) -> BuildingGeo:
        """
        Resolve coordinates and Street View metadata for a building target.
        Tries Place Details with cached_place_id first, falling back to Text Search.
        """
        lat: Optional[float] = None
        lng: Optional[float] = None

        if cached_place_id:
            lat, lng = await self.fetch_coordinates_by_place_id(cached_place_id)

        if lat is None or lng is None:
            query = (
                f"{building.name}, {building.address}"
                if building.address and building.address.strip()
                else f"{building.name}, {building.city}, NY"
            )
            lat, lng = await self.fetch_coordinates_by_text_search(query)

        has_sv = False
        sv_status: Optional[str] = None

        if lat is not None and lng is not None:
            has_sv, sv_status = await self.check_street_view_metadata(lat, lng)
        else:
            sv_status = "NO_COORDINATES"

        now_iso = datetime.now(timezone.utc).isoformat()
        return BuildingGeo(
            latitude=lat,
            longitude=lng,
            has_street_view=has_sv,
            street_view_status=sv_status,
            updated_at=now_iso,
        )


async def enrich_building_geo(
    building: BuildingTarget,
    db: Any,
    client: GoogleGeoClient,
    dry_run: bool = False,
    force: bool = False,
) -> Optional[BuildingGeo]:
    """
    Enrich building with coordinates and Street View metadata.
    Enforces permanent Firestore caching unless force=True.
    In dry-run mode, logs results and never writes to Firestore.
    """
    cached_place_id: Optional[str] = None

    # 1. Check Permanent Firestore Cache
    if db is not None:
        try:
            doc_ref = db.collection("buildings").document(building.slug)
            snapshot = doc_ref.get()
            if snapshot.exists:
                data = snapshot.to_dict() or {}
                cached_place_id = data.get("google_place_id")
                lat = data.get("latitude")
                lng = data.get("longitude")
                has_sv = data.get("has_street_view")

                if not force and lat is not None and lng is not None and has_sv is not None:
                    logger.info(
                        "Using cached Google Geo coordinates for %s (lat=%s, lng=%s, has_street_view=%s)",
                        building.name,
                        lat,
                        lng,
                        has_sv,
                    )
                    return BuildingGeo(
                        latitude=float(lat),
                        longitude=float(lng),
                        has_street_view=bool(has_sv),
                        street_view_status="CACHED",
                        updated_at=data.get("geo_updated_at"),
                    )
        except Exception as exc:
            logger.warning(
                "Failed reading cached geo from Firestore for %s: %s",
                building.name,
                exc,
            )

    # 2. Resolve Coordinates and Street View Metadata
    try:
        geo = await client.get_building_geo(building, cached_place_id=cached_place_id)
    except Exception as exc:
        logger.warning(
            "Geo resolution error for %s: %s",
            building.name,
            exc,
        )
        return None

    # 3. Dry-Run Handling
    if dry_run or db is None:
        logger.info(
            "[DRY-RUN] Geocoded %s: lat=%s, lng=%s, has_street_view=%s (%s)",
            building.name,
            geo.latitude,
            geo.longitude,
            geo.has_street_view,
            geo.street_view_status,
        )
        return geo

    # 4. Production Mode: Persist geo fields to Firestore
    if geo.latitude is not None and geo.longitude is not None:
        try:
            now_iso = geo.updated_at or datetime.now(timezone.utc).isoformat()
            payload = {
                "latitude": geo.latitude,
                "longitude": geo.longitude,
                "has_street_view": geo.has_street_view,
                "geo_updated_at": now_iso,
            }
            # Critical Firestore rule: merge=True, never overwrite reviews or evaluations
            db.collection("buildings").document(building.slug).set(payload, merge=True)
            logger.info(
                "Updated Geo in Firestore for %s: lat=%s, lng=%s, has_street_view=%s (%s)",
                building.name,
                geo.latitude,
                geo.longitude,
                geo.has_street_view,
                geo.street_view_status,
            )
        except Exception as exc:
            logger.warning(
                "Failed updating Geo in Firestore for %s: %s",
                building.name,
                exc,
            )

    return geo
