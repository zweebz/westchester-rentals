"""
Bozzuto (`BozzutoEngine`) and AvalonBay (`AvalonEngine`) scrapers for Westchester Rentals.

Targets:
- Two Clinton Park (`two-clinton-park`, `scraper_engine="bozzuto"`)
- Avalon Harrison (`avalon-harrison`, `scraper_engine="avalon"`)
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
import httpx

from scraper.engines import (
    BaseScraperEngine,
    ScrapedUnitPayload,
    format_layout_label,
    has_valid_portal_markup,
    is_valid_rent,
    parse_available_date,
    parse_currency,
    sanitize_unit_number,
)
from scraper.engines.rentcafe import DEFAULT_HEADERS

logger = logging.getLogger(__name__)


class BozzutoEngine(BaseScraperEngine):
    """Scraper engine for Bozzuto-managed properties (Two Clinton Park)."""

    engine_name: str = "bozzuto"

    CANDIDATE_PATHS = ("", "floor-plans/", "floorplans", "available-apartments")

    async def fetch_raw(self) -> Dict[str, Any]:
        parsed = urlparse(self.building.website_url)
        domain_root = f"{parsed.scheme}://{parsed.netloc}"

        candidate_urls: List[str] = []
        seen_urls: Set[str] = set()

        seen_urls.add(self.building.website_url)
        candidate_urls.append(self.building.website_url)

        for rel_path in self.CANDIDATE_PATHS:
            if not rel_path:
                continue
            target_url = urljoin(f"{domain_root}/", rel_path.lstrip("/"))
            if target_url not in seen_urls:
                seen_urls.add(target_url)
                candidate_urls.append(target_url)

        pages: List[Dict[str, str]] = []

        headers = dict(DEFAULT_HEADERS)
        headers["Referer"] = f"{domain_root}/"

        async with httpx.AsyncClient(
            headers=headers,
            follow_redirects=True,
            timeout=10.0,
        ) as client:
            for target_url in candidate_urls:
                try:
                    resp = await client.get(target_url)
                    if resp.status_code == 200 and resp.text:
                        pages.append({"url": str(resp.url), "body": resp.text})
                except httpx.HTTPError as exc:
                    logger.debug("Bozzuto HTTP error for %s: %s", target_url, exc)

        return {"building_slug": self.building.slug, "pages": pages}

    async def parse_units(
        self, raw_payload: str | Dict[str, Any]
    ) -> List[ScrapedUnitPayload]:
        pages: List[Dict[str, str]] = []
        if isinstance(raw_payload, str):
            pages = [{"url": self.building.website_url, "body": raw_payload}]
        elif isinstance(raw_payload, dict):
            pages = raw_payload.get("pages", [])

        seen_units: Dict[str, ScrapedUnitPayload] = {}

        # 1. Check for SightMap embeds (e.g. Two Clinton Park sightmap.com/embed/5evekk5nvqo)
        async with httpx.AsyncClient(
            headers=DEFAULT_HEADERS, follow_redirects=True, timeout=10.0
        ) as client:
            for page in pages:
                page_url = page.get("url") or self.building.website_url
                body = page.get("body") or ""
                if "sightmap.com" in body or "sightmap.com" in page_url:
                    sightmap_units = await self.fetch_sightmap_with_tracking(
                        client, body or page_url, self.building.website_url
                    )
                    for unit in sightmap_units:
                        if unit.bedrooms == 2:
                            seen_units[unit.unit_number] = unit

        # 2. Parse Bozzuto DOM floor plan cards only when SightMap API did not already verify inventory
        if not self.last_sightmap_api_verified:
            for page in pages:
                page_url = page.get("url") or self.building.website_url
                body = page.get("body") or ""
                if not body:
                    continue

                soup = BeautifulSoup(body, "html.parser")
                for card in soup.select(
                    ".floorplan-card, .bozzuto-unit, .unit-row, .fp-item, [data-bedrooms='2']"
                ):
                    text = card.get_text(" ", strip=True)
                    if not re.search(r"\b2\s*(?:bed|br|bedroom)\b", text, re.I):
                        continue

                    title_el = card.select_one(".unit-number, .fp-name, h3, h4")
                    if not title_el:
                        continue
                    unit_num = sanitize_unit_number(title_el.get_text(" ", strip=True))
                    rent = parse_currency(text)
                    if not unit_num or unit_num == "UNKNOWN":
                        continue
                    if not is_valid_rent(rent):
                        self.last_skipped_unpriced_count += 1
                        logger.info(
                            "Skipping unpriced/placeholder Bozzuto card for %s: unit=%s rent=%r",
                            self.building.name,
                            unit_num,
                            rent,
                        )
                        continue

                    if unit_num in seen_units:
                        continue

                    sqft_match = re.search(
                        r"\b([0-9]{1,2},?[0-9]{3}|[7-9][0-9]{2})\s*(?:sq\.?\s*ft\.?|sf)\b",
                        text,
                        re.I,
                    )
                    sqft = (
                        int(sqft_match.group(1).replace(",", "")) if sqft_match else None
                    )

                    seen_units[unit_num] = ScrapedUnitPayload(
                        unit_number=unit_num,
                        layout="2BR / 2BA",
                        bedrooms=2,
                        bathrooms=2.0,
                        sqft=sqft,
                        rent_monthly=rent,
                        gross_rent=rent,
                        net_effective_rent=rent,
                        available_date=parse_available_date(text),
                        floorplan_name=title_el.get_text(" ", strip=True),
                        direct_url=page_url,
                    )

        # 3. Direct SightMap fallback if property site stripped/blocked the embed
        if not seen_units and not self.last_sightmap_api_verified:
            fallback_units = await self.fetch_configured_sightmap_fallback()
            for unit in fallback_units:
                if unit.bedrooms == 2:
                    seen_units[unit.unit_number] = unit

        # 4. Fallback to Playwright with asset blocking and accordion expansion if 0 units
        if not seen_units and not self.last_sightmap_api_verified:
            logger.info(
                "Static Bozzuto parsing found 0 units for %s; attempting Playwright render with asset blocking...",
                self.building.name,
            )
            pw_units = await self._fetch_and_parse_playwright()
            for unit in pw_units:
                if unit.bedrooms == 2:
                    seen_units[unit.unit_number] = unit

        if not seen_units:
            logger.warning(
                "No live 2BR units parsed from %s (%s)",
                self.building.name,
                self.building.website_url,
            )

        return list(seen_units.values())

    async def _fetch_and_parse_playwright(self) -> List[ScrapedUnitPayload]:
        """Render page using headless Playwright with asset blocking and accordion expansion."""
        results: List[ScrapedUnitPayload] = []
        try:
            from playwright.async_api import async_playwright
            from scraper.engines import (
                configure_playwright_asset_blocking,
                expand_2br_accordions,
            )

            async with async_playwright() as pw:
                browser = await pw.chromium.launch(headless=True)
                try:
                    context = await browser.new_context(
                        user_agent=DEFAULT_HEADERS["User-Agent"]
                    )
                    page = await context.new_page()
                    await configure_playwright_asset_blocking(page)
                    await page.goto(
                        self.building.website_url,
                        wait_until="domcontentloaded",
                        timeout=15000,
                    )
                    await page.wait_for_timeout(2000)
                    await expand_2br_accordions(page)
                    content = await page.content()
                    title = await page.title()
                    final_url = page.url

                    if "just a moment..." in title.lower() or "challenge-platform" in content:
                        self.last_bot_blocked = True
                        logger.warning(
                            "Cloudflare Turnstile anti-bot challenge detected for %s; automated headless access gated",
                            self.building.name,
                        )
                        raise RuntimeError(
                            f"Cloudflare Anti-Bot Challenge gated on {self.building.name} ({self.building.website_url})"
                        )

                    if has_valid_portal_markup(content):
                        self.last_portal_verified = True

                    async with httpx.AsyncClient(
                        headers=DEFAULT_HEADERS, timeout=12.0
                    ) as client:
                        sightmap_units = await self.fetch_sightmap_with_tracking(
                            client, content, final_url
                        )
                        for u in sightmap_units:
                            if u.bedrooms == 2:
                                results.append(u)
                finally:
                    await browser.close()
        except RuntimeError:
            raise
        except Exception as exc:
            logger.debug(
                "Bozzuto Playwright fallback error for %s: %s",
                self.building.name,
                exc,
            )

        return results


class AvalonEngine(BaseScraperEngine):
    """Scraper engine for AvalonBay properties (Avalon Harrison)."""

    engine_name: str = "avalon"

    async def fetch_raw(self) -> Dict[str, Any]:
        pages: List[Dict[str, str]] = []
        async with httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
            timeout=12.0,
        ) as client:
            try:
                resp = await client.get(self.building.website_url)
                if resp.status_code == 200 and resp.text:
                    pages.append({"url": str(resp.url), "body": resp.text})
            except httpx.HTTPError as exc:
                logger.debug(
                    "Avalon HTTP error for %s: %s", self.building.website_url, exc
                )

        return {"building_slug": self.building.slug, "pages": pages}

    async def parse_units(
        self, raw_payload: str | Dict[str, Any]
    ) -> List[ScrapedUnitPayload]:
        pages: List[Dict[str, str]] = []
        if isinstance(raw_payload, str):
            pages = [{"url": self.building.website_url, "body": raw_payload}]
        elif isinstance(raw_payload, dict):
            pages = raw_payload.get("pages", [])

        seen_units: Dict[str, ScrapedUnitPayload] = {}

        for page in pages:
            page_url = page.get("url") or self.building.website_url
            body = page.get("body") or ""
            if not body:
                continue

            soup = BeautifulSoup(body, "html.parser")

            # 1. Parse Fusion.globalContent.units embedded in page scripts
            for script in soup.find_all("script"):
                raw_script = (script.string or "").strip()
                if "Fusion.globalContent" in raw_script:
                    match = re.search(
                        r"Fusion\.globalContent\s*=\s*({[\s\S]*?});\s*Fusion\.",
                        raw_script,
                    )
                    if match:
                        try:
                            gc = json.loads(match.group(1))
                            for u in gc.get("units", []):
                                if u.get("bedroomNumber") == 2:
                                    unit_num = sanitize_unit_number(
                                        u.get("unitName") or u.get("unitNumber")
                                    )
                                    if not unit_num or unit_num == "UNKNOWN":
                                        continue

                                    baths = float(u.get("bathroomNumber", 2.0))
                                    sqft_raw = u.get("squareFeet")
                                    sqft = (
                                        int(float(sqft_raw)) if sqft_raw else None
                                    )
                                    prices = (
                                        u.get("startingAtPricesUnfurnished") or {}
                                    ).get("prices") or {}
                                    rent = float(
                                        prices.get("price")
                                        or prices.get("netEffectivePrice")
                                        or 0
                                    )
                                    if not is_valid_rent(rent):
                                        self.last_skipped_unpriced_count += 1
                                        logger.info(
                                            "Skipping unpriced/placeholder Avalon Fusion unit for %s: unit=%s rent=%r",
                                            self.building.name,
                                            unit_num,
                                            rent,
                                        )
                                        continue

                                    net_rent = float(
                                        prices.get("netEffectivePrice") or rent
                                    )
                                    avail_raw = u.get("availableDateUnfurnished")
                                    avail_date = parse_available_date(avail_raw)
                                    fp_name = (u.get("floorPlan") or {}).get("name")
                                    direct_url = u.get("url") or page_url
                                    concession = None
                                    promos = u.get("promotions") or []
                                    if promos:
                                        concession = (
                                            promos[0].get("promotionDescription")
                                            or promos[0].get("promotionTitle")
                                        )

                                    seen_units[unit_num] = ScrapedUnitPayload(
                                        unit_number=unit_num,
                                        layout=format_layout_label(2, baths),
                                        bedrooms=2,
                                        bathrooms=baths,
                                        sqft=sqft,
                                        rent_monthly=rent,
                                        gross_rent=rent,
                                        net_effective_rent=net_rent,
                                        concession_notes=concession,
                                        available_date=avail_date,
                                        floorplan_name=fp_name,
                                        direct_url=direct_url,
                                    )
                        except Exception as exc:
                            logger.debug("Failed parsing Fusion.globalContent: %s", exc)

            # 2. Check Next.js __NEXT_DATA__ or application/json blobs
            for script in soup.find_all("script"):
                raw_script = (script.string or "").strip()
                if not raw_script:
                    continue
                if script.get("id") == "__NEXT_DATA__" or script.get("type") in (
                    "application/json",
                    "application/ld+json",
                ):
                    for unit in self._parse_avalon_json(raw_script, page_url):
                        if unit.bedrooms == 2 and unit.unit_number not in seen_units:
                            seen_units[unit.unit_number] = unit

            # 3. Check rendered Avalon unit cards
            for card in soup.select(
                "[data-testid*='unit'], .apartment-card, .unit-item, .floor-plan-card"
            ):
                text = card.get_text(" ", strip=True)
                if not re.search(r"\b2\s*(?:bed|br|bedroom)\b", text, re.I):
                    continue
                rent = parse_currency(text)
                if not is_valid_rent(rent):
                    self.last_skipped_unpriced_count += 1
                    logger.info(
                        "Skipping unpriced/placeholder Avalon DOM card for %s: rent=%r",
                        self.building.name,
                        rent,
                    )
                    continue
                apt_match = re.search(
                    r"(?:Apt\.?|Unit|#)\s*([A-Za-z0-9\-]+)", text, re.I
                )
                if not apt_match:
                    continue
                unit_num = sanitize_unit_number(apt_match.group(1))
                if unit_num in seen_units:
                    continue
                sqft_match = re.search(
                    r"\b([0-9]{1,2},?[0-9]{3}|[7-9][0-9]{2})\s*(?:sq\.?\s*ft\.?|sf)\b",
                    text,
                    re.I,
                )
                sqft = (
                    int(sqft_match.group(1).replace(",", "")) if sqft_match else None
                )
                seen_units[unit_num] = ScrapedUnitPayload(
                    unit_number=unit_num,
                    layout="2BR / 2BA",
                    bedrooms=2,
                    bathrooms=2.0,
                    sqft=sqft,
                    rent_monthly=rent,
                    gross_rent=rent,
                    net_effective_rent=rent,
                    available_date=parse_available_date(text),
                    direct_url=page_url,
                )

        if not seen_units:
            logger.warning(
                "No live 2BR units parsed from %s (%s)",
                self.building.name,
                self.building.website_url,
            )

        return list(seen_units.values())

    def _parse_avalon_json(
        self, raw_json: str, page_url: str
    ) -> List[ScrapedUnitPayload]:
        try:
            data = json.loads(raw_json)
        except (ValueError, TypeError):
            return []

        found: List[ScrapedUnitPayload] = []

        def _walk(node: Any) -> None:
            if isinstance(node, dict):
                apt_num = (
                    node.get("apartmentNumber")
                    or node.get("unit_number")
                    or node.get("apartmentCode")
                )
                beds = node.get("bedrooms") or node.get("bedroomNumber")
                if apt_num and beds is not None:
                    try:
                        bed_int = int(float(beds))
                    except (ValueError, TypeError):
                        bed_int = 0
                    if bed_int == 2:
                        pricing = node.get("pricing") if isinstance(node.get("pricing"), dict) else {}
                        rent = parse_currency(
                            node.get("rent_monthly")
                            or pricing.get("effectiveRent")
                            or pricing.get("askingRent")
                            or node.get("price")
                        )
                        if not is_valid_rent(rent):
                            self.last_skipped_unpriced_count += 1
                            logger.info(
                                "Skipping unpriced/placeholder Avalon JSON unit for %s: unit=%s rent=%r",
                                self.building.name,
                                sanitize_unit_number(apt_num),
                                rent,
                            )
                        else:
                            baths_raw = (
                                node.get("bathrooms") or node.get("bathroomNumber") or 2.0
                            )
                            try:
                                baths = float(baths_raw)
                            except (ValueError, TypeError):
                                baths = 2.0
                            sqft_raw = node.get("sqft") or node.get("apartmentSize")
                            try:
                                sqft = int(float(sqft_raw)) if sqft_raw else None
                            except (ValueError, TypeError):
                                sqft = None
                            avail = (
                                node.get("available_date")
                                or node.get("availableDate")
                                or pricing.get("availableDate")
                            )
                            found.append(
                                ScrapedUnitPayload(
                                    unit_number=sanitize_unit_number(apt_num),
                                    layout=format_layout_label(2, baths),
                                    bedrooms=2,
                                    bathrooms=baths,
                                    sqft=sqft,
                                    rent_monthly=rent,
                                    gross_rent=rent,
                                    net_effective_rent=rent,
                                    available_date=parse_available_date(avail),
                                    floorplan_name=node.get("floorPlanName"),
                                    direct_url=page_url,
                                )
                            )
                for val in node.values():
                    _walk(val)
            elif isinstance(node, list):
                for item in node:
                    _walk(item)

        _walk(data)
        return found

