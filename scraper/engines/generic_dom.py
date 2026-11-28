"""
Generic headless Playwright DOM scraper (`GenericDomEngine`) for Westchester Rentals.

Targets JavaScript-heavy single-page applications (`scraper_engine="custom"`):
- 25 North Lex (`25-north-lex`)
"""

from __future__ import annotations

from datetime import date, datetime
import logging
import re
from typing import Any, Dict, List

from bs4 import BeautifulSoup
import httpx

from scraper.engines import (
    BaseScraperEngine,
    ScrapedUnitPayload,
    configure_playwright_asset_blocking,
    expand_2br_accordions,
    format_layout_label,
    is_valid_rent,
    parse_available_date,
    parse_currency,
    sanitize_unit_number,
)
from scraper.engines.rentcafe import DEFAULT_HEADERS

logger = logging.getLogger(__name__)


class GenericDomEngine(BaseScraperEngine):
    """
    Headless Playwright DOM parser for single-page application apartment portals.
    Configured with asset blocking (aborts images, fonts, media, stylesheets)
    and dynamic accordion expansion for 2-bedroom listings.
    """

    engine_name: str = "custom"

    async def fetch_raw(self) -> Dict[str, Any]:
        """Render the property portal with headless Chromium via Playwright, with asset blocking."""
        html_body = ""
        final_url = self.building.website_url
        bot_challenge_detected = False

        try:
            from playwright.async_api import async_playwright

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
                    page_title = await page.title()

                    # Detect Cloudflare / bot challenges
                    if any(
                        token in page_title.lower()
                        for token in ("just a moment...", "security verification", "attention required")
                    ):
                        bot_challenge_detected = True
                        logger.warning(
                            "Bot challenge detected on %s (%s)",
                            self.building.name,
                            self.building.website_url,
                        )

                    if not bot_challenge_detected:
                        await expand_2br_accordions(page)
                        await page.wait_for_timeout(500)

                    html_body = await page.content()
                    final_url = page.url
                finally:
                    await browser.close()
        except Exception as exc:
            logger.debug(
                "Playwright headless render skipped/fell back for %s: %s",
                self.building.name,
                exc,
            )

        if not html_body and not bot_challenge_detected:
            async with httpx.AsyncClient(
                headers=DEFAULT_HEADERS,
                follow_redirects=True,
                timeout=12.0,
            ) as client:
                try:
                    resp = await client.get(self.building.website_url)
                    if resp.status_code == 200:
                        html_body = resp.text
                        final_url = str(resp.url)
                    elif resp.status_code == 403:
                        bot_challenge_detected = True
                except httpx.HTTPError as exc:
                    logger.debug(
                        "GenericDom httpx fallback error for %s: %s",
                        self.building.website_url,
                        exc,
                    )

        return {
            "url": final_url,
            "body": html_body,
            "bot_challenge_detected": bot_challenge_detected,
        }

    async def parse_units(
        self, raw_payload: str | Dict[str, Any]
    ) -> List[ScrapedUnitPayload]:
        """
        Parse rendered DOM nodes, SPACES.initialData, and SightMap widgets for 2-bedroom listings.
        Returns an empty list [] if no live units are found; never uses synthetic baselines.
        """
        import json
        if isinstance(raw_payload, str):
            page_url = self.building.website_url
            body = raw_payload
            bot_blocked = False
        else:
            page_url = raw_payload.get("url") or self.building.website_url
            body = raw_payload.get("body") or ""
            bot_blocked = raw_payload.get("bot_challenge_detected", False)

        seen_units: Dict[str, ScrapedUnitPayload] = {}

        if bot_blocked:
            logger.warning(
                "Building %s is gated by an anti-bot challenge (e.g. Cloudflare Turnstile). Checking SightMap fallback if configured.",
                self.building.name,
            )
            fallback_units = await self.fetch_configured_sightmap_fallback()
            if self.last_sightmap_api_verified:
                self.last_bot_blocked = False
            for unit in fallback_units:
                if unit.bedrooms == 2:
                    seen_units[unit.unit_number] = unit
            return list(seen_units.values())

        if body:
            # 1. Custom parser for The Alary (e.g. '13r 2 bed 2 bath $4,400 Available')
            if self.building.slug == "the-alary":
                alary_units = self._parse_alary_units(body, page_url)
                for unit in alary_units:
                    if unit.bedrooms == 2:
                        seen_units[unit.unit_number] = unit

            # 2. Custom parser for The Huguenot (e.g. 'The Knickerbocker Starting at $4,200')
            if self.building.slug == "the-huguenot":
                huguenot_units = self._parse_huguenot_units(body, page_url)
                for unit in huguenot_units:
                    if unit.bedrooms == 2:
                        seen_units[unit.unit_number] = unit

            # 3. Check for SPACES.initialData embedded by 25 North Lex
            if "SPACES.initialData" in body:
                match = re.search(r"SPACES\.initialData\s*=\s*({[\s\S]*?});\s*</script>", body)
                if match:
                    try:
                        data = json.loads(match.group(1))
                        for u in data.get("units", {}).get("data", []):
                            if str(u.get("bedroom_count")) == "2":
                                unit_num = sanitize_unit_number(u.get("unit_number"))
                                if not unit_num or unit_num == "UNKNOWN":
                                    continue
                                rent = parse_currency(u.get("price"))
                                if not is_valid_rent(rent):
                                    self.last_skipped_unpriced_count += 1
                                    logger.info(
                                        "Skipping unpriced/placeholder SPACES unit for %s: unit=%s rent=%r",
                                        self.building.name,
                                        unit_num,
                                        rent,
                                    )
                                    continue
                                baths = float(u.get("bathroom_count", 2.0))
                                sqft_raw = u.get("area")
                                sqft = int(float(sqft_raw)) if sqft_raw else None
                                avail_date = parse_available_date(u.get("available_on"))
                                seen_units[unit_num] = ScrapedUnitPayload(
                                    unit_number=unit_num,
                                    layout=format_layout_label(2, baths),
                                    bedrooms=2,
                                    bathrooms=baths,
                                    sqft=sqft,
                                    rent_monthly=rent,
                                    gross_rent=rent,
                                    net_effective_rent=rent,
                                    available_date=avail_date,
                                    floorplan_name=u.get("plan_name"),
                                    direct_url=page_url,
                                )
                    except Exception as exc:
                        logger.debug("Failed parsing SPACES.initialData: %s", exc)

            # 4. Check for SightMap widgets
            if "sightmap.com" in body or "sightmap.com" in page_url:
                async with httpx.AsyncClient(headers=DEFAULT_HEADERS, follow_redirects=True, timeout=12.0) as client:
                    sightmap_units = await self.fetch_sightmap_with_tracking(
                        client, body or page_url, self.building.website_url
                    )
                    if self.last_sightmap_api_verified:
                        self.last_bot_blocked = False
                    for unit in sightmap_units:
                        if unit.bedrooms == 2 and unit.unit_number not in seen_units:
                            seen_units[unit.unit_number] = unit

            # 5. Check rendered DOM cards (skip when SightMap API already returned verified inventory)
            if not self.last_sightmap_api_verified:
                soup = BeautifulSoup(body, "html.parser")
                candidates = soup.select(
                    ".unit-card, .apartment-card, .floorplan-card, .availability-row, tr[data-unit], [class*='unit-row']"
                )
                for idx, node in enumerate(candidates, start=1):
                    text = node.get_text(" ", strip=True)
                    if not re.search(r"\b2\s*(?:bed|br|bedroom)\b", text, re.I):
                        continue
                    rent = parse_currency(text)
                    if not is_valid_rent(rent):
                        self.last_skipped_unpriced_count += 1
                        logger.info(
                            "Skipping unpriced/placeholder DOM card for %s: card=%d rent=%r",
                            self.building.name,
                            idx,
                            rent,
                        )
                        continue
                    unit_match = re.search(
                        r"(?:Apt\.?|Unit|#)\s*([A-Za-z0-9\-]+)", text, re.I
                    )
                    raw_u = unit_match.group(1) if unit_match else f"2BR-{idx}"
                    unit_number = sanitize_unit_number(raw_u)
                    if unit_number in seen_units:
                        continue
                    sqft_match = re.search(
                        r"\b([0-9]{1,2},?[0-9]{3}|[7-9][0-9]{2})\s*(?:sq\.?\s*ft\.?|sf)\b",
                        text,
                        re.I,
                    )
                    sqft = (
                        int(sqft_match.group(1).replace(",", "")) if sqft_match else None
                    )
                    seen_units[unit_number] = ScrapedUnitPayload(
                        unit_number=unit_number,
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

        if not seen_units and not self.last_sightmap_api_verified:
            fallback_units = await self.fetch_configured_sightmap_fallback()
            if self.last_sightmap_api_verified:
                self.last_bot_blocked = False
            for unit in fallback_units:
                if unit.bedrooms == 2:
                    seen_units[unit.unit_number] = unit

        if not seen_units and not bot_blocked:
            logger.warning(
                "No live 2BR units parsed from %s (%s)",
                self.building.name,
                self.building.website_url,
            )

        return list(seen_units.values())

    def _parse_alary_units(
        self, html_body: str, page_url: str
    ) -> List[ScrapedUnitPayload]:
        """Parse live unit cards from The Alary availability page."""
        results: List[ScrapedUnitPayload] = []
        soup = BeautifulSoup(html_body, "html.parser")
        full_text = soup.get_text(" ", strip=True)

        # Regex targeting unit availability tokens like '13r 2 bed 2 bath $4,400 Available'
        matches = re.finditer(
            r"\b([0-9]{1,2}[A-Za-z])\s*([0-9])\s*bed\s*([0-9](?:\.5)?)\s*bath(?:\s*\+\s*Den)?\s*\$([0-9,]+)\s*(Available)?",
            full_text,
            re.IGNORECASE,
        )
        for m in matches:
            raw_unit, beds_str, baths_str, rent_str, _ = m.groups()
            try:
                beds = int(beds_str)
                baths = float(baths_str)
                rent = float(rent_str.replace(",", ""))
            except (ValueError, TypeError):
                continue

            if beds != 2:
                continue

            if not is_valid_rent(rent):
                self.last_skipped_unpriced_count += 1
                logger.info(
                    "Skipping unpriced/placeholder Alary unit for %s: unit=%s rent=%r",
                    self.building.name,
                    raw_unit,
                    rent,
                )
                continue

            unit_number = sanitize_unit_number(raw_unit)
            results.append(
                ScrapedUnitPayload(
                    unit_number=unit_number,
                    layout=format_layout_label(beds, baths),
                    bedrooms=2,
                    bathrooms=baths,
                    sqft=None,
                    rent_monthly=rent,
                    gross_rent=rent,
                    net_effective_rent=rent,
                    available_date=date.today(),
                    floorplan_name=f"The Alary {unit_number.upper()}",
                    direct_url=page_url,
                )
            )

        return results

    def _parse_huguenot_units(
        self, html_body: str, page_url: str
    ) -> List[ScrapedUnitPayload]:
        """Parse 2-bedroom floorplans from The Huguenot homepage."""
        results: List[ScrapedUnitPayload] = []
        soup = BeautifulSoup(html_body, "html.parser")
        text = soup.get_text(" ", strip=True)

        if "knickerbocker" in text.lower():
            rent_match = re.search(
                r"knickerbocker[\s\S]{0,100}\$([0-9,]+)", text, re.I
            )
            rent = parse_currency(rent_match.group(0)) if rent_match else None
            if not is_valid_rent(rent):
                self.last_skipped_unpriced_count += 1
                logger.info(
                    "Skipping unpriced/placeholder Huguenot floorplan for %s: floorplan='The Knickerbocker' rent=%r",
                    self.building.name,
                    rent,
                )
                return results

            results.append(
                ScrapedUnitPayload(
                    unit_number="knickerbocker",
                    layout="2BR / 2BA",
                    bedrooms=2,
                    bathrooms=2.0,
                    sqft=1028,
                    rent_monthly=rent,
                    gross_rent=rent,
                    net_effective_rent=rent,
                    available_date=date.today(),
                    floorplan_name="The Knickerbocker",
                    direct_url=page_url,
                )
            )

        return results

