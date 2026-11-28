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
import re
from typing import Any, Dict, List, Optional, Type

import firebase_admin
from firebase_admin import credentials, firestore
from pydantic import BaseModel, Field, field_validator

from scraper.config import BuildingTarget, SEARCH_CRITERIA, SearchCriteria

logger = logging.getLogger(__name__)

SERVICE_ACCOUNT_PATH = "scraper/serviceAccountKey.json"
MIN_VALID_MONTHLY_RENT: float = 1000.0

_BOT_BLOCK_TOKENS = (
    "just a moment...",
    "challenge-platform",
    "cf-browser-verification",
    "attention required! | cloudflare",
    "security verification",
    "this website uses a security service to protect against malicious bots",
    "_cf_chl_opt",
    "enable javascript and cookies to continue",
    "access denied",
)

# Passive Cloudflare JS detection beacon injected into normal HTTP 200 RentCafe/SecureCafe pages.
# Stripping this specific passive script URL prevents false-positive WAF blocks while preserving
# detection of real Cloudflare interstitial/Turnstile challenge pages.
_PASSIVE_CF_JSD_RE = re.compile(
    r"/cdn-cgi/challenge-platform/(?:h/[a-z0-9]+/)?scripts/jsd/main\.js",
    flags=re.IGNORECASE,
)

_PORTAL_MARKUP_TOKENS = (
    "availunitrow",
    "sightmap.com/embed/",
    "appfolio",
    "rentcafe",
    "realpage",
    "fp-card",
    "floorplan-card",
    "unit-card",
    "unit-row",
    "avail-unit-row",
    "getfloorplandetails",
    "spaces.initialdata",
    "jd-fp-selector",
    "listing-item",
    "bozzuto-unit",
)


def is_valid_rent(
    rent: Optional[float],
    min_rent: float = MIN_VALID_MONTHLY_RENT,
) -> bool:
    """
    Return True only when `rent` is a finite numeric monthly rent >= `min_rent` ($1,000).
    Rejects None, 0, negative values, and low placeholder values (e.g., 'Call for Price').
    """
    if rent is None or isinstance(rent, bool):
        return False
    try:
        val = float(rent)
    except (ValueError, TypeError):
        return False
    return val >= min_rent


def detect_bot_block(html: Optional[str]) -> bool:
    """Return True if an HTML response indicates a Cloudflare/WAF anti-bot challenge."""
    if not html or not isinstance(html, str):
        return False
    cleaned = _PASSIVE_CF_JSD_RE.sub("", html).lower()
    return any(token in cleaned for token in _BOT_BLOCK_TOKENS)


def has_valid_portal_markup(html: Optional[str]) -> bool:
    """
    Return True when HTML loaded cleanly without an anti-bot challenge and
    contains recognizable apartment/floorplan portal markup.
    """
    if not html or not isinstance(html, str) or len(html) < 400:
        return False
    if detect_bot_block(html):
        return False
    lower = html.lower()
    return any(token in lower for token in _PORTAL_MARKUP_TOKENS)

_IMMEDIATE_TOKENS = {
    "available now",
    "now",
    "immediate",
    "immediately",
    "move in now",
    "ready now",
    "vacant",
    "today",
    "available today",
}

_UNKNOWN_DATE_TOKENS = {
    "",
    "n/a",
    "na",
    "none",
    "null",
    "tbd",
    "call",
    "call for details",
    "call for availability",
    "contact us",
    "inquire",
    "inquire for details",
    "coming soon",
}

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%m/%d/%y",
    "%m-%d-%Y",
    "%m-%d-%y",
    "%Y/%m/%d",
    "%b %d, %Y",
    "%B %d, %Y",
    "%b. %d, %Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d %Y",
    "%B %d %Y",
)


def parse_available_date(
    raw_value: Any,
    reference_today: Optional[date] = None,
) -> Optional[date]:
    """
    Resiliently parse unit availability dates from heterogeneous property portals.

    - Tokens like 'Available Now', 'Immediate', 'Now', 'Available Today', 'Ready Now'
      normalize to today's date (`reference_today` or `date.today()`).
    - Tokens like 'Inquire', 'Call for details', 'TBD', null, or empty normalize to `None`.
    - Handles ISO strings, slash/dash dates, and textual month formats without raising exceptions.
    - Strictly never matches the April 15-30, 2027 target window for immediate or null availability.
    """
    today = reference_today or date.today()
    if raw_value is None:
        return None

    if isinstance(raw_value, datetime):
        return raw_value.date()

    if isinstance(raw_value, date):
        return raw_value

    if not isinstance(raw_value, str):
        raw_value = str(raw_value)

    cleaned = raw_value.strip()
    if not cleaned:
        return None

    # Strip common prefixes such as "Available: ", "Avail ", "Move-in: "
    cleaned_lower = re.sub(
        r"^(available\s*(on|date)?\s*[:\-]?|move[\-\s]*in\s*[:\-]?|avail\.?\s*[:\-]?)\s*",
        "",
        cleaned.lower(),
    ).strip()

    if cleaned.lower() in _IMMEDIATE_TOKENS or cleaned_lower in _IMMEDIATE_TOKENS:
        return today

    if cleaned.lower() in _UNKNOWN_DATE_TOKENS or cleaned_lower in _UNKNOWN_DATE_TOKENS:
        return None

    # Try ISO 8601 datetime strings (e.g. "2027-04-18T00:00:00Z")
    iso_candidate = cleaned.split("T")[0].strip()
    for candidate in (cleaned, cleaned_lower.title(), iso_candidate):
        for fmt in _DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue

    # Try extracting an embedded date pattern (MM/DD/YYYY, MM/DD/YY, or YYYY-MM-DD)
    iso_match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", cleaned)
    if iso_match:
        try:
            return datetime.strptime(iso_match.group(1), "%Y-%m-%d").date()
        except ValueError:
            pass

    slash_match = re.search(r"\b(\d{1,2}/\d{1,2}/\d{2,4})\b", cleaned)
    if slash_match:
        token = slash_match.group(1)
        for fmt in ("%m/%d/%Y", "%m/%d/%y"):
            try:
                return datetime.strptime(token, fmt).date()
            except ValueError:
                continue

    text_match = re.search(
        r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b", cleaned
    )
    if text_match:
        normalized_text = f"{text_match.group(1)} {int(text_match.group(2))}, {text_match.group(3)}"
        for fmt in ("%b %d, %Y", "%B %d, %Y"):
            try:
                return datetime.strptime(normalized_text, fmt).date()
            except ValueError:
                continue

    logger.debug("Could not parse available_date from %r; normalizing to None", raw_value)
    return None


def parse_currency(raw_value: Any) -> Optional[float]:
    """Extract numeric monthly rent from strings like '$4,250 - $4,500/mo' or '$4250'."""
    if raw_value is None:
        return None
    if isinstance(raw_value, (int, float)):
        val = float(raw_value)
        return val if val > 0 else None

    text = str(raw_value).strip()
    if not text:
        return None

    # First look for an explicit dollar sign: e.g. $4,250, $ 4,250, $4250
    dollar_match = re.search(
        r"\$\s*([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{3,5})(?:\.[0-9]{1,2})?", text
    )
    if dollar_match:
        try:
            val = float(dollar_match.group(1).replace(",", "").strip())
            return val if val > 0 else None
        except ValueError:
            pass

    # If no dollar sign, ensure text indicates rent and is NOT followed by sqft / sf / feet
    if any(k in text.lower() for k in ("call", "inquire", "tbd", "contact")):
        return None

    match = re.search(
        r"\b([1-9][0-9]{3,4})\b(?!\s*(?:sq|sf|feet|inches|cm|m\b))",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        try:
            val = float(match.group(1).replace(",", "").strip())
            return val if 800 <= val <= 35000 else None
        except ValueError:
            return None

    return None


def sanitize_unit_number(raw_unit: Any) -> str:
    """
    Standardize unit numbers for Firestore document keys `{building_slug}_{sanitized_unit}`.
    Lowercases, strips 'apt/unit/#', removes spaces/symbols, and removes leading zeros before numbers.
    e.g., '#04-B' -> '4b', 'Unit 012' -> '12', '4B' -> '4b'.
    """
    text = str(raw_unit or "").strip().lower()
    text = re.sub(r"^(apt\.?|apartment|unit|#)\s*", "", text).strip()
    text = re.sub(r"[^a-z0-9]", "", text)
    # Strip leading zeros if followed by characters/digits (e.g. 04b -> 4b, 012 -> 12), but preserve single '0'
    text = re.sub(r"^0+(?=[0-9a-z])", "", text)
    return text or "unknown"


BLOCKED_RESOURCE_TYPES = {"image", "media", "font", "stylesheet"}
BLOCKED_EXTENSIONS = (
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".svg",
    ".gif",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".css",
)


async def configure_playwright_asset_blocking(page: Any) -> None:
    """Abort requests for images, fonts, stylesheets, and media to accelerate page loads 3-5x."""
    async def _handle_route(route: Any) -> None:
        try:
            req = route.request
            url_lower = req.url.lower().split("?")[0]
            if req.resource_type in BLOCKED_RESOURCE_TYPES:
                await route.abort()
            elif any(url_lower.endswith(ext) for ext in BLOCKED_EXTENSIONS):
                await route.abort()
            else:
                await route.continue_()
        except Exception:
            try:
                await route.continue_()
            except Exception:
                pass

    try:
        await page.route("**/*", _handle_route)
    except Exception as exc:
        logger.debug("Failed configuring Playwright route interception: %s", exc)


async def expand_2br_accordions(page: Any) -> int:
    """
    Query and click all 2-bedroom accordion headers, tabs, and availability toggles
    to ensure child unit rows are rendered in DOM before extraction.
    """
    clicked_count = 0
    candidate_selectors = [
        "button:has-text('2 Bed')",
        "button:has-text('2-Bed')",
        "button:has-text('2BR')",
        "button:has-text('2 Bedroom')",
        "a:has-text('2 Bed')",
        "a:has-text('2-Bed')",
        "a:has-text('2BR')",
        "a:has-text('2 Bedroom')",
        "[data-toggle]:has-text('2 Bed')",
        ".accordion-header:has-text('2 Bed')",
        ".fp-header:has-text('2 Bed')",
        ".floorplan-header:has-text('2 Bed')",
        "button:has-text('View Availability')",
        "button:has-text('Check Availability')",
        "a:has-text('View Units')",
        "a:has-text('View Available')",
    ]
    for selector in candidate_selectors:
        try:
            elements = await page.query_selector_all(selector)
            for el in elements:
                try:
                    if await el.is_visible():
                        # Guard against clicking full navigational links that unload the page
                        tag_name = await el.evaluate("e => e.tagName.toLowerCase()")
                        if tag_name == "a":
                            href = (await el.get_attribute("href")) or ""
                            if href and not href.startswith("#") and not href.startswith("javascript"):
                                continue
                        await el.click(timeout=1000)
                        clicked_count += 1
                        await page.wait_for_timeout(200)
                except Exception:
                    continue
        except Exception:
            continue
    return clicked_count


def format_layout_label(bedrooms: int, bathrooms: float) -> str:
    """Format a normalized layout label such as '2BR / 2BA' or '2BR / 1BA'."""
    bath_str = (
        str(int(bathrooms))
        if float(bathrooms).is_integer()
        else f"{bathrooms:.1f}"
    )
    return f"{bedrooms}BR / {bath_str}BA"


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


_SIGHTMAP_UNIT_CACHE: Dict[str, List[ScrapedUnitPayload]] = {}
_SIGHTMAP_UNPRICED_CACHE: Dict[str, int] = {}


def clear_sightmap_cache() -> None:
    """Clear the in-memory SightMap unit cache for a new scraper run."""
    _SIGHTMAP_UNIT_CACHE.clear()
    _SIGHTMAP_UNPRICED_CACHE.clear()


async def fetch_sightmap_units(
    client: Any,
    html_or_url: str,
    default_url: str,
    stats: Optional[Dict[str, Any]] = None,
) -> List[ScrapedUnitPayload]:
    """
    Extract live 2BR units from an Engrain SightMap embed URL or page content.
    Handles iframe src attributes, script tag patterns, JSON embed URLs, and direct API URLs.
    Caches parsed units by embed ID to avoid redundant HTTP requests during the same scrape run.
    """
    import json
    embed_ids: List[str] = []

    # Check if html_or_url is itself a direct sightmap embed URL
    direct_match = re.search(r"sightmap\.com/embed/([a-zA-Z0-9]+)", html_or_url)
    if direct_match:
        eid = direct_match.group(1)
        if len(eid) >= 6 and eid.lower() not in {"api", "embed"}:
            embed_ids.append(eid)

    # Regex handling both iframe src, script tag patterns, and escaped JSON strings:
    # e.g.: <iframe src="https://sightmap.com/embed/8ywk5r56wlx
    # e.g.: "embed_url":"https:\/\/sightmap.com\/embed\/l8xvr3d5vjk
    # e.g.: "sightmapEmbedUrl":"https:\/\/sightmap.com\/embed\/d7p1qm68wkx
    # e.g.: src='https://sightmap.com/embed/...'
    found_ids = re.findall(
        r"https?:[\\/]+sightmap\.com[\\/]+embed[\\/]+([a-zA-Z0-9]+)", html_or_url
    )
    for eid in found_ids:
        if len(eid) < 6 or eid.lower() in {"api", "embed"}:
            continue
        if eid not in embed_ids:
            embed_ids.append(eid)

    results: List[ScrapedUnitPayload] = []

    for embed_id in embed_ids:
        if embed_id in _SIGHTMAP_UNIT_CACHE:
            logger.debug(
                "SightMap embed %s found in cache (%d units); skipping redundant fetch",
                embed_id,
                len(_SIGHTMAP_UNIT_CACHE[embed_id]),
            )
            if stats is not None:
                stats["api_verified"] = True
                stats["unpriced_skipped"] = stats.get("unpriced_skipped", 0) + _SIGHTMAP_UNPRICED_CACHE.get(embed_id, 0)
            for u in _SIGHTMAP_UNIT_CACHE[embed_id]:
                results.append(u.model_copy())
            continue

        embed_units: List[ScrapedUnitPayload] = []
        embed_unpriced = 0
        embed_url = f"https://sightmap.com/embed/{embed_id}"
        try:
            r = await client.get(embed_url, timeout=12.0)
            if r.status_code != 200:
                continue

            # Extract the REST API URL from window.__APP_CONFIG__
            idx = r.text.find("https://sightmap.com/app/api/v1/")
            if idx == -1:
                continue
            end_idx = r.text.find('"', idx)
            api_url = r.text[idx:end_idx]

            r_api = await client.get(api_url, timeout=12.0)
            if r_api.status_code != 200:
                continue

            data = r_api.json().get("data", {})
            if isinstance(data, dict) and isinstance(data.get("units"), list):
                if stats is not None:
                    stats["api_verified"] = True
            fps: Dict[Any, Dict[str, Any]] = {}
            for fp in data.get("floor_plans", []):
                raw_name = fp.get("name", "")
                try:
                    name_obj = json.loads(raw_name)
                    fp_name = name_obj.get("name", raw_name) if isinstance(name_obj, dict) else raw_name
                except Exception:
                    fp_name = raw_name

                beds_val = fp.get("bedroom_count")
                try:
                    beds = int(float(beds_val)) if beds_val is not None else 0
                except (ValueError, TypeError):
                    beds = 0

                baths_val = fp.get("bathroom_count")
                try:
                    baths = float(baths_val) if baths_val is not None else 2.0
                except (ValueError, TypeError):
                    baths = 2.0

                fps[fp.get("id")] = {
                    "name": fp_name,
                    "beds": beds,
                    "baths": baths,
                    "area": fp.get("area", {}).get("min") if isinstance(fp.get("area"), dict) else fp.get("area"),
                }

            for u in data.get("units", []):
                fp = fps.get(u.get("floor_plan_id"), {})
                if fp.get("beds") != 2:
                    continue

                unit_num = sanitize_unit_number(u.get("unit_number"))
                if not unit_num or unit_num == "UNKNOWN":
                    continue

                rent = parse_currency(u.get("price"))
                if not is_valid_rent(rent):
                    embed_unpriced += 1
                    logger.info(
                        "Skipping unpriced/placeholder SightMap unit %s (floorplan=%r, raw_price=%r)",
                        unit_num,
                        fp.get("name"),
                        u.get("price"),
                    )
                    continue

                sqft_raw = u.get("area") or fp.get("area")
                try:
                    sqft = int(float(sqft_raw)) if sqft_raw else None
                except (ValueError, TypeError):
                    sqft = None

                avail_date = parse_available_date(u.get("available_on"))
                baths = fp.get("baths", 2.0)

                unit_payload = ScrapedUnitPayload(
                    unit_number=unit_num,
                    layout=format_layout_label(2, baths),
                    bedrooms=2,
                    bathrooms=baths,
                    sqft=sqft,
                    rent_monthly=rent,
                    gross_rent=rent,
                    net_effective_rent=rent,
                    available_date=avail_date,
                    floorplan_name=fp.get("name"),
                    direct_url=default_url,
                )
                embed_units.append(unit_payload)
                results.append(unit_payload)

            if stats is not None:
                stats["unpriced_skipped"] = stats.get("unpriced_skipped", 0) + embed_unpriced
            _SIGHTMAP_UNIT_CACHE[embed_id] = list(embed_units)
            _SIGHTMAP_UNPRICED_CACHE[embed_id] = embed_unpriced

        except Exception as exc:
            logger.debug("Failed parsing SightMap embed %s: %s", embed_id, exc)

    return results


class PriceHistoryEntry(BaseModel):
    """Historical pricing and availability snapshot for a tracked 2BR unit."""

    date: str  # ISO date string (YYYY-MM-DD)
    rent_monthly: float
    net_effective_rent: Optional[float] = None
    available_date: Optional[str] = None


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

    @field_validator("available_date", mode="before")
    @classmethod
    def _validate_available_date(cls, value: Any) -> Optional[date]:
        return parse_available_date(value)

    @field_validator("unit_number", mode="before")
    @classmethod
    def _validate_unit_number(cls, value: Any) -> str:
        return sanitize_unit_number(value)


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
        self.last_bot_blocked: bool = False
        self.last_portal_verified: bool = False
        self.last_sightmap_api_verified: bool = False
        self.last_skipped_unpriced_count: int = 0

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
        1. Strictly 2-Bedroom layout (`bedrooms == 2`).
        2. Building allows 2 cats (`criteria.pet_filter.cats_allowed`).
        3. Valid priced monthly rent (`>= $1,000/mo`, excluding 'Call for Price' placeholders).
        """
        if not self.criteria.pet_filter.cats_allowed:
            return False

        if unit.bedrooms != self.criteria.target_bedrooms:
            return False

        return is_valid_rent(unit.rent_monthly)

    def _update_fetch_health(self, raw_payload: Any) -> None:
        """
        Inspect the fetched raw payload to distinguish a healthy portal response
        (with valid floorplan/unit HTML) from an outage or anti-bot challenge.
        """
        if isinstance(raw_payload, str):
            if detect_bot_block(raw_payload):
                self.last_bot_blocked = True
            elif has_valid_portal_markup(raw_payload):
                self.last_portal_verified = True
            return

        if not isinstance(raw_payload, dict):
            return

        if raw_payload.get("bot_challenge_detected"):
            self.last_bot_blocked = True
            return

        bodies: List[str] = []
        if isinstance(raw_payload.get("body"), str) and raw_payload["body"]:
            bodies.append(raw_payload["body"])
        pages = raw_payload.get("pages")
        if isinstance(pages, list):
            for p in pages:
                if isinstance(p, dict) and isinstance(p.get("body"), str) and p["body"]:
                    bodies.append(p["body"])

        if not bodies:
            return

        any_valid = any(has_valid_portal_markup(b) for b in bodies)
        all_blocked = all(detect_bot_block(b) for b in bodies)
        if any_valid:
            self.last_portal_verified = True
        elif all_blocked:
            self.last_bot_blocked = True

    def is_in_target_move_in_window(self, available_date: Optional[date]) -> bool:
        """
        Strictly check if a unit's available date falls inside the primary target window:
        April 15, 2027 – April 30, 2027.
        Returns False when `available_date` is None or outside April 15–30, 2027.
        """
        if available_date is None:
            return False
        return (
            self.criteria.move_in_window_start
            <= available_date
            <= self.criteria.move_in_window_end
        )

    def is_in_april_2027_window(self, available_date: Optional[date]) -> bool:
        """
        Check if a unit's available date falls within April 2027 (April 1–30, 2027).
        Returns False when `available_date` is None so unknown/immediate dates never
        falsely trigger April 2027 window alerts.
        """
        if available_date is None:
            return False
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
        IMPORTANT: Completely omits the `evaluations` and `dualEvaluation` keys
        so `set(data, merge=True)` never overwrites existing reviews from Zach or Ima.
        """
        sanitized_unit = sanitize_unit_number(unit.unit_number)
        doc_id = f"{self.building.slug}_{sanitized_unit}"
        raw = unit.model_dump()
        raw.pop("evaluations", None)
        raw.pop("dualEvaluation", None)

        avail_iso: Optional[str] = None
        if isinstance(raw.get("available_date"), (date, datetime)):
            avail_iso = raw["available_date"].isoformat()
        elif isinstance(raw.get("available_date"), str):
            avail_iso = raw["available_date"]

        now_iso = datetime.now(timezone.utc).isoformat()
        data: Dict[str, Any] = {
            "id": doc_id,
            "building_id": self.building.slug,
            "building_slug": self.building.slug,
            "unit_number": sanitized_unit,
            "layout": raw.get("layout") or "2BR / 2BA",
            "layout_name": raw.get("floorplan_name") or raw.get("layout") or "2BR",
            "bedrooms": 2,
            "bathrooms": float(raw.get("bathrooms", 2.0)),
            "sqft": raw.get("sqft"),
            "rent_monthly": raw.get("rent_monthly"),
            "gross_rent": raw.get("gross_rent") or raw.get("rent_monthly"),
            "net_effective_rent": raw.get("net_effective_rent") or raw.get("rent_monthly"),
            "concession_notes": raw.get("concession_notes"),
            "available_date": avail_iso,
            "floorplan_name": raw.get("floorplan_name"),
            "floorplan_url": raw.get("direct_url") or self.building.website_url,
            "direct_listing_url": raw.get("direct_url") or self.building.website_url,
            "direct_url": raw.get("direct_url") or self.building.website_url,
            "is_active": True,
            "last_scraped_at": now_iso,
            "last_seen_at": now_iso,
        }
        # Strictly guarantee reviews and historical fields are never overwritten
        data.pop("evaluations", None)
        data.pop("dualEvaluation", None)
        data.pop("price_history", None)
        data.pop("first_seen_at", None)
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

    async def fetch_sightmap_with_tracking(
        self,
        client: Any,
        html_or_url: str,
        default_url: Optional[str] = None,
    ) -> List[ScrapedUnitPayload]:
        """Fetch SightMap units while updating portal verification and skipped-unpriced telemetry."""
        stats: Dict[str, Any] = {"api_verified": False, "unpriced_skipped": 0}
        units = await fetch_sightmap_units(
            client,
            html_or_url,
            default_url or self.building.website_url,
            stats=stats,
        )
        if stats.get("api_verified"):
            self.last_sightmap_api_verified = True
            self.last_portal_verified = True
        self.last_skipped_unpriced_count += int(stats.get("unpriced_skipped") or 0)
        return units

    async def fetch_configured_sightmap_fallback(
        self,
        client: Optional[Any] = None,
    ) -> List[ScrapedUnitPayload]:
        """
        Query the building's configured `sightmap_embed_id` directly when the
        property website strips/blocks SightMap embeds (e.g. datacenter IP WAF).
        """
        embed_id = getattr(self.building, "sightmap_embed_id", None)
        if not embed_id:
            return []

        embed_url = f"https://sightmap.com/embed/{embed_id}"
        logger.info(
            "Trying configured SightMap fallback (%s) for %s",
            embed_id,
            self.building.name,
        )
        if client is not None:
            return await self.fetch_sightmap_with_tracking(
                client, embed_url, self.building.website_url
            )

        import httpx
        from scraper.engines.rentcafe import DEFAULT_HEADERS

        async with httpx.AsyncClient(
            headers=DEFAULT_HEADERS, follow_redirects=True, timeout=12.0
        ) as owned_client:
            return await self.fetch_sightmap_with_tracking(
                owned_client, embed_url, self.building.website_url
            )

    async def scrape(self) -> List[ScrapedUnitPayload]:
        """Execute fetch -> parse -> 2BR & valid-price filter pipeline without writing to Firestore."""
        logger.info(
            "Starting %s scraper for %s (%s)",
            self.engine_name,
            self.building.name,
            self.building.website_url,
        )
        self.last_bot_blocked = False
        self.last_portal_verified = False
        self.last_sightmap_api_verified = False
        self.last_skipped_unpriced_count = 0

        raw_payload = await self.fetch_raw()
        self._update_fetch_health(raw_payload)
        all_units = await self.parse_units(raw_payload)

        filtered: List[ScrapedUnitPayload] = []
        skipped_unpriced = 0
        for u in all_units:
            if not self.matches_criteria(u):
                if u.bedrooms == self.criteria.target_bedrooms and not is_valid_rent(
                    u.rent_monthly
                ):
                    skipped_unpriced += 1
                    logger.info(
                        "Skipping unpriced/placeholder 2BR unit for %s: unit=%s floorplan=%r rent_monthly=%r",
                        self.building.name,
                        u.unit_number,
                        u.floorplan_name,
                        u.rent_monthly,
                    )
                continue
            filtered.append(u)

        self.last_skipped_unpriced_count += skipped_unpriced

        # Guard SightMap-backed buildings: never treat a stripped property shell as a
        # verified 0-unit response unless the SightMap API itself returned HTTP 200 data.
        if (
            getattr(self.building, "sightmap_embed_id", None)
            and not self.last_sightmap_api_verified
            and not filtered
            and self.last_skipped_unpriced_count == 0
        ):
            self.last_portal_verified = False

        logger.info(
            "Scraped %d total units (%d priced 2BR units, %d unpriced/placeholder skipped) for %s",
            len(all_units),
            len(filtered),
            self.last_skipped_unpriced_count,
            self.building.name,
        )
        return filtered

    async def run(self, persist: bool = True) -> List[ScrapedUnitPayload]:
        """Execute fetch -> parse -> filter -> optional Firestore upsert pipeline."""
        filtered = await self.scrape()
        if persist and filtered:
            self.upsert_units(filtered)
        return filtered


def get_engine_for_building(
    building: BuildingTarget,
    criteria: SearchCriteria = SEARCH_CRITERIA,
    service_account_path: str = SERVICE_ACCOUNT_PATH,
) -> BaseScraperEngine:
    """Instantiate the appropriate scraper engine for a `BuildingTarget`."""
    from scraper.engines.bozzuto_avalon import AvalonEngine, BozzutoEngine
    from scraper.engines.generic_dom import GenericDomEngine
    from scraper.engines.realpage import RealPageEngine
    from scraper.engines.rentcafe import RentCafeEngine

    registry: Dict[str, Type[BaseScraperEngine]] = {
        "rentcafe": RentCafeEngine,
        "realpage": RealPageEngine,
        "bozzuto": BozzutoEngine,
        "avalon": AvalonEngine,
        "custom": GenericDomEngine,
    }
    engine_cls = registry.get(building.scraper_engine, GenericDomEngine)
    return engine_cls(
        building=building,
        criteria=criteria,
        service_account_path=service_account_path,
    )


__all__ = [
    "BaseScraperEngine",
    "MIN_VALID_MONTHLY_RENT",
    "PriceHistoryEntry",
    "ScrapedUnitPayload",
    "clear_sightmap_cache",
    "configure_playwright_asset_blocking",
    "detect_bot_block",
    "expand_2br_accordions",
    "fetch_sightmap_units",
    "format_layout_label",
    "get_engine_for_building",
    "get_firestore_client",
    "has_valid_portal_markup",
    "is_valid_rent",
    "parse_available_date",
    "parse_currency",
    "sanitize_unit_number",
]
