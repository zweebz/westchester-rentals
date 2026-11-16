"""
Google Places API (New) integration for property reviews and ratings.

Queries Google Places API (New) endpoints:
- Text Search: POST https://places.googleapis.com/v1/places:searchText
- Place Details: GET https://places.googleapis.com/v1/places/{place_id}

Enriches target luxury buildings with Google star ratings, user review counts,
and direct Google Maps URLs, caching place IDs in Firestore to avoid redundant queries.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import os
from typing import Any, Dict, Optional

from dotenv import load_dotenv
import httpx

# Ensure environment variables from .env.local and .env are loaded
load_dotenv(".env.local")
load_dotenv()

from scraper.config import BuildingTarget

logger = logging.getLogger("scraper.places")


@dataclass
class GooglePlaceReview:
    """Normalized Google Place review and metadata for a property."""

    place_id: str
    rating: Optional[float]
    review_count: Optional[int]
    maps_url: Optional[str]
    display_name: Optional[str] = None
    updated_at: Optional[str] = None


class GooglePlacesClient:
    """
    Client for Google Places API (New).
    Handles Text Search and Place Details lookup with field masking.
    """

    TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
    PLACE_DETAILS_URL_BASE = "https://places.googleapis.com/v1/places"

    TEXT_SEARCH_FIELD_MASK = (
        "places.id,places.displayName,places.rating,places.userRatingCount,places.googleMapsUri"
    )
    # CRITICAL: Place Details field mask MUST NOT have the 'places.' prefix
    PLACE_DETAILS_FIELD_MASK = (
        "id,displayName,rating,userRatingCount,googleMapsUri"
    )

    def __init__(self, api_key: Optional[str] = None, timeout: float = 10.0) -> None:
        if api_key is not None:
            self.api_key = api_key.strip() if isinstance(api_key, str) else api_key
        else:
            env_key = os.getenv("GOOGLE_PLACES_API_KEY")
            self.api_key = env_key.strip() if env_key else ""
        self.timeout = timeout

    async def search_place(self, query: str) -> Optional[GooglePlaceReview]:
        """
        Search for a place using Google Places API (New) Text Search.
        POST https://places.googleapis.com/v1/places:searchText
        """
        if not self.api_key:
            logger.warning(
                "GOOGLE_PLACES_API_KEY is not configured. Skipping Places Text Search for '%s'.",
                query,
            )
            return None

        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": self.TEXT_SEARCH_FIELD_MASK,
        }
        payload = {"textQuery": query}

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.TEXT_SEARCH_URL,
                    headers=headers,
                    json=payload,
                )
                if response.status_code != 200:
                    logger.warning(
                        "Google Places Text Search returned HTTP %d for query '%s': %s",
                        response.status_code,
                        query,
                        response.text[:200],
                    )
                    return None

                data = response.json()
                places = data.get("places")
                if not places or not isinstance(places, list):
                    logger.info("No places returned from Text Search for query '%s'", query)
                    return None

                first_place = places[0]
                return self._parse_place_data(first_place)
        except Exception as exc:
            logger.warning(
                "Google Places Text Search failed for query '%s': %s",
                query,
                exc,
            )
            return None

    async def get_place_details(self, place_id: str) -> Optional[GooglePlaceReview]:
        """
        Fetch place details using Google Places API (New) Place Details.
        GET https://places.googleapis.com/v1/places/{place_id}
        """
        if not self.api_key:
            logger.warning(
                "GOOGLE_PLACES_API_KEY is not configured. Skipping Place Details lookup for '%s'.",
                place_id,
            )
            return None

        if not place_id:
            return None

        url = f"{self.PLACE_DETAILS_URL_BASE}/{place_id}"
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": self.PLACE_DETAILS_FIELD_MASK,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(url, headers=headers)
                if response.status_code != 200:
                    logger.warning(
                        "Google Place Details returned HTTP %d for place_id '%s': %s",
                        response.status_code,
                        place_id,
                        response.text[:200],
                    )
                    return None

                data = response.json()
                return self._parse_place_data(data, fallback_place_id=place_id)
        except Exception as exc:
            logger.warning(
                "Google Place Details lookup failed for place_id '%s': %s",
                place_id,
                exc,
            )
            return None

    def _parse_place_data(
        self,
        data: Dict[str, Any],
        fallback_place_id: Optional[str] = None,
    ) -> Optional[GooglePlaceReview]:
        """Normalize place payload from either Text Search or Place Details."""
        place_id = data.get("id") or fallback_place_id
        if not place_id:
            return None

        raw_rating = data.get("rating")
        rating: Optional[float] = None
        if raw_rating is not None:
            try:
                rating = float(raw_rating)
            except (ValueError, TypeError):
                rating = None

        raw_count = data.get("userRatingCount")
        review_count: Optional[int] = None
        if raw_count is not None:
            try:
                review_count = int(raw_count)
            except (ValueError, TypeError):
                review_count = None

        maps_url = data.get("googleMapsUri")

        display_name: Optional[str] = None
        raw_name = data.get("displayName")
        if isinstance(raw_name, dict):
            display_name = raw_name.get("text")
        elif isinstance(raw_name, str):
            display_name = raw_name

        now_iso = datetime.now(timezone.utc).isoformat()

        return GooglePlaceReview(
            place_id=place_id,
            rating=rating,
            review_count=review_count,
            maps_url=maps_url,
            display_name=display_name,
            updated_at=now_iso,
        )

    async def get_or_fetch_reviews(
        self,
        building: BuildingTarget,
        cached_place_id: Optional[str] = None,
    ) -> Optional[GooglePlaceReview]:
        """
        Fetch reviews for a building target.
        If cached_place_id is provided, tries Place Details first to avoid redundant Text Search.
        If cached_place_id is missing or details lookup fails, falls back to Text Search.
        """
        if cached_place_id:
            logger.info(
                "Using cached Google Place ID for %s: %s",
                building.name,
                cached_place_id,
            )
            review = await self.get_place_details(cached_place_id)
            if review is not None:
                return review
            logger.warning(
                "Cached Place Details lookup returned None for %s (%s); falling back to Text Search.",
                building.name,
                cached_place_id,
            )

        # Build search query using building name and full address or city
        if building.address and building.address.strip():
            query = f"{building.name}, {building.address.strip()}"
        else:
            query = f"{building.name}, {building.city}, NY"

        logger.info(
            "Performing Google Places Text Search for %s with query: '%s'",
            building.name,
            query,
        )
        return await self.search_place(query)


async def enrich_building_google_reviews(
    building: BuildingTarget,
    db: Any,
    client: GooglePlacesClient,
    dry_run: bool = False,
) -> Optional[GooglePlaceReview]:
    """
    Look up Google Places review data for a building, respecting cached Place IDs in Firestore.
    In production mode (`dry_run=False` and `db is not None`), writes/merges reviews to Firestore
    under `buildings/{building.slug}`.
    In dry-run mode, logs the result without writing.
    Never raises an exception — logs any warning and returns None on failure.
    """
    cached_place_id: Optional[str] = None

    if db is not None:
        try:
            doc_ref = db.collection("buildings").document(building.slug)
            snapshot = doc_ref.get()
            if snapshot.exists:
                doc_data = snapshot.to_dict() or {}
                cached_place_id = doc_data.get("google_place_id")
        except Exception as exc:
            logger.warning(
                "Failed reading cached google_place_id from Firestore for %s: %s",
                building.name,
                exc,
            )

    try:
        review = await client.get_or_fetch_reviews(
            building=building,
            cached_place_id=cached_place_id,
        )
    except Exception as exc:
        logger.warning(
            "Places review fetch error for %s: %s",
            building.name,
            exc,
        )
        return None

    if review is None:
        return None

    if dry_run or db is None:
        rating_str = f"{review.rating:.1f}" if review.rating is not None else "N/A"
        count_str = str(review.review_count) if review.review_count is not None else "0"
        logger.info(
            "[DRY-RUN] Fetched Google Reviews for %s: %s★ (%s reviews, place_id=%s)",
            building.name,
            rating_str,
            count_str,
            review.place_id,
        )
        return review

    # Live Firestore mode: Persist Google Review fields
    try:
        now_iso = review.updated_at or datetime.now(timezone.utc).isoformat()
        payload = {
            "google_place_id": review.place_id,
            "google_rating": review.rating,
            "google_review_count": review.review_count,
            "google_maps_url": review.maps_url,
            "google_reviews_updated_at": now_iso,
        }
        db.collection("buildings").document(building.slug).set(payload, merge=True)
        rating_str = f"{review.rating:.1f}" if review.rating is not None else "N/A"
        count_str = str(review.review_count) if review.review_count is not None else "0"
        logger.info(
            "Updated Google Reviews in Firestore for %s: %s★ (%s reviews, place_id=%s)",
            building.name,
            rating_str,
            count_str,
            review.place_id,
        )
    except Exception as exc:
        logger.warning(
            "Failed updating Google Reviews in Firestore for %s: %s",
            building.name,
            exc,
        )

    return review
