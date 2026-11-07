"""
Generic headless Playwright DOM scraper (`GenericDomEngine`) for Westchester Rentals.

Targets JavaScript-heavy single-page applications (`scraper_engine="custom"`):
- 25 North Lex (`25-north-lex`)
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List

from bs4 import BeautifulSoup
import httpx

from scraper.engines import (
    BaseScraperEngine,
    ScrapedUnitPayload,
    fetch_sightmap_units,
    format_layout_label,
    parse_available_date,
    parse_currency,
    sanitize_unit_number,
)
from scraper.engines.rentcafe import DEFAULT_HEADERS

logger = logging.getLogger(__name__)


class GenericDomEngine(BaseScraperEngine):
    """
    Headless Playwright DOM parser for single-page application apartment portals.
    Falls back cleanly to `httpx` + `BeautifulSoup` if Playwright browser binaries
    are not installed in the current environment.
    """

    engine_name: str = "custom"

    async def fetch_raw(self) -> Dict[str, Any]:
        """Render the property portal with headless Chromium via Playwright, with `httpx` fallback."""
        html_body = ""
        final_url = self.building.website_url

        try:
            from playwright.async_api import async_playwright

            async with async_playwright() as pw:
                browser = await pw.chromium.launch(headless=True)
                try:
                    context = await browser.new_context(
                        user_agent=DEFAULT_HEADERS["User-Agent"]
                    )
                    page = await context.new_page()
                    await page.goto(
                        self.building.website_url,
                        wait_until="domcontentloaded",
                        timeout=15000,
                    )
                    await page.wait_for_timeout(1500)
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

        if not html_body:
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
                except httpx.HTTPError as exc:
                    logger.debug(
                        "GenericDom httpx fallback error for %s: %s",
                        self.building.website_url,
                        exc,
                    )

        return {"url": final_url, "body": html_body}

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
        else:
            page_url = raw_payload.get("url") or self.building.website_url
            body = raw_payload.get("body") or ""

        seen_units: Dict[str, ScrapedUnitPayload] = {}

        if body:
            # 1. Check for SPACES.initialData embedded by 25 North Lex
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
                                if rent is None:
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

            # 2. Check for SightMap widgets
            if "sightmap.com" in body or "sightmap.com" in page_url:
                async with httpx.AsyncClient(headers=DEFAULT_HEADERS, follow_redirects=True, timeout=12.0) as client:
                    sightmap_units = await fetch_sightmap_units(client, body or page_url, self.building.website_url)
                    for unit in sightmap_units:
                        if unit.bedrooms == 2 and unit.unit_number not in seen_units:
                            seen_units[unit.unit_number] = unit

            # 3. Check rendered DOM cards
            soup = BeautifulSoup(body, "html.parser")
            candidates = soup.select(
                ".unit-card, .apartment-card, .floorplan-card, .availability-row, tr[data-unit]"
            )
            for node in candidates:
                text = node.get_text(" ", strip=True)
                if not re.search(r"\b2\s*(?:bed|br|bedroom)\b", text, re.I):
                    continue
                rent = parse_currency(text)
                if rent is None:
                    continue
                unit_match = re.search(
                    r"(?:Apt\.?|Unit|#)\s*([A-Za-z0-9\-]+)", text, re.I
                )
                if not unit_match:
                    continue
                unit_number = sanitize_unit_number(unit_match.group(1))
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

        if not seen_units:
            logger.warning(
                "No live 2BR units parsed from %s (%s)",
                self.building.name,
                self.building.website_url,
            )

        return list(seen_units.values())

