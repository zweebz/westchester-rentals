"""
RentCafe scraper engine (`RentCafeEngine`) for Westchester Rentals.

Targets RentCafe-backed luxury buildings:
- 360 Huguenot (`360-huguenot`)
- Stella (`stella-new-rochelle`)
- 3THIRTY3 (`3thirty3`)
- The Continuum (`the-continuum`)
- Sawyer Place (`sawyer-place`)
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
    detect_bot_block,
    format_layout_label,
    has_valid_portal_markup,
    is_valid_rent,
    parse_available_date,
    parse_currency,
    sanitize_unit_number,
)

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Sec-Ch-Ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
}


class RentCafeEngine(BaseScraperEngine):
    """
    Scraper engine for RentCafe & SightMap-backed apartment portals.

    Queries standard RentCafe endpoints (`/availableunits.aspx`, `/floorplans`,
    SightMap widgets, and embedded JSON-LD / floorplan scripts) via `httpx.AsyncClient`
    and normalizes live 2BR units without mock fallbacks.
    """

    engine_name: str = "rentcafe"

    CANDIDATE_PATHS = (
        "",
        "floorplans/",
        "floorplans",
        "floor-plans",
        "sightmap/",
        "availableunits.aspx",
        "floorplans.aspx",
    )

    async def fetch_raw(self) -> Dict[str, Any]:
        """
        Query candidate RentCafe availability endpoints using `httpx.AsyncClient`.
        Resolves candidate paths against domain root to prevent duplicate concatenation.
        Collects HTML/JSON bodies that return HTTP 200.
        """
        parsed = urlparse(self.building.website_url)
        domain_root = f"{parsed.scheme}://{parsed.netloc}"

        candidate_urls: List[str] = []
        seen_urls: Set[str] = set()

        # Always start with website_url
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
                        pages.append(
                            {
                                "url": str(resp.url),
                                "content_type": resp.headers.get("content-type", ""),
                                "body": resp.text,
                            }
                        )
                        # Stop early if we found an explicit availableunits table or floorplan list
                        if (
                            "AvailUnitRow" in resp.text
                            or "GetFloorPlanDetails" in resp.text
                            or "fp-card" in resp.text
                        ):
                            break
                    else:
                        logger.debug(
                            "RentCafe probe %s returned HTTP %s",
                            target_url,
                            resp.status_code,
                        )
                except httpx.HTTPError as exc:
                    logger.debug("RentCafe HTTP error for %s: %s", target_url, exc)

        return {"building_slug": self.building.slug, "pages": pages}

    async def parse_units(
        self, raw_payload: str | Dict[str, Any]
    ) -> List[ScrapedUnitPayload]:
        """
        Extract and normalize live 2BR units from RentCafe HTML/JSON responses and SightMap widgets.
        Returns an empty list [] if no live units are found; never uses synthetic baselines.
        """
        pages: List[Dict[str, str]] = []
        if isinstance(raw_payload, str):
            pages = [{"url": self.building.website_url, "body": raw_payload}]
        elif isinstance(raw_payload, dict):
            pages = raw_payload.get("pages", [])

        seen_units: Dict[str, ScrapedUnitPayload] = {}

        async with httpx.AsyncClient(headers=DEFAULT_HEADERS, follow_redirects=True, timeout=12.0) as client:
            # 1. Check for embedded or direct SightMap widgets across all pages first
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

            # 2-3. Parse JSON / HTML only when SightMap API did not already provide authoritative unit inventory
            if not self.last_sightmap_api_verified:
                for page in pages:
                    page_url = page.get("url") or self.building.website_url
                    body = page.get("body") or ""
                    if not body:
                        continue

                    # 2. Try direct JSON payload if endpoint returned JSON
                    for unit in self._parse_json_string(body, page_url):
                        if unit.bedrooms == 2:
                            seen_units[unit.unit_number] = unit

                    # 3. Parse HTML via BeautifulSoup (unit rows and embedded scripts before marketing floorplan cards)
                    soup = BeautifulSoup(body, "html.parser")
                    for unit in self._parse_avail_unit_rows(soup, page_url):
                        if unit.bedrooms == 2:
                            seen_units[unit.unit_number] = unit

                    for unit in self._parse_embedded_scripts(soup, page_url):
                        if unit.bedrooms == 2 and unit.unit_number not in seen_units:
                            seen_units[unit.unit_number] = unit

                    if not seen_units:
                        for unit in self._parse_floorplan_cards(soup, page_url):
                            if unit.bedrooms == 2 and unit.unit_number not in seen_units:
                                seen_units[unit.unit_number] = unit

            # 3b. Direct SightMap fallback if property site stripped/blocked the embed (e.g. datacenter IP WAF)
            if not seen_units and not self.last_sightmap_api_verified:
                fallback_units = await self.fetch_configured_sightmap_fallback(client)
                for unit in fallback_units:
                    if unit.bedrooms == 2:
                        seen_units[unit.unit_number] = unit

        # 4. If static parsing yielded 0 units (and SightMap API wasn't already verified empty), execute Playwright fallback
        if not seen_units and not self.last_sightmap_api_verified:
            logger.info(
                "Static RentCafe parsing found 0 units for %s; attempting Playwright render with asset blocking...",
                self.building.name,
            )
            pw_target_url = (
                pages[0].get("url")
                if pages and isinstance(pages[0], dict) and pages[0].get("url")
                else self.building.website_url
            )
            pw_units = await self._fetch_and_parse_playwright(target_url=pw_target_url)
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

    async def _fetch_and_parse_playwright(
        self, target_url: Optional[str] = None
    ) -> List[ScrapedUnitPayload]:
        """Render page using headless Playwright with asset blocking and accordion expansion."""
        results: List[ScrapedUnitPayload] = []
        url_to_visit = target_url or self.building.website_url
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
                        url_to_visit,
                        wait_until="domcontentloaded",
                        timeout=15000,
                    )
                    await page.wait_for_timeout(2000)
                    await expand_2br_accordions(page)
                    content = await page.content()
                    title = await page.title()
                    final_url = page.url

                    if "just a moment..." in title.lower() or detect_bot_block(content):
                        self.last_bot_blocked = True
                        logger.warning(
                            "Cloudflare Turnstile anti-bot challenge detected for %s; automated headless access gated",
                            self.building.name,
                        )
                        raise RuntimeError(
                            f"Cloudflare Anti-Bot Challenge gated on {self.building.name} ({url_to_visit})"
                        )

                    if has_valid_portal_markup(content):
                        self.last_portal_verified = True

                    # Check for SightMap widgets rendered dynamically
                    async with httpx.AsyncClient(
                        headers=DEFAULT_HEADERS, timeout=12.0
                    ) as client:
                        sightmap_units = await self.fetch_sightmap_with_tracking(
                            client, content, final_url
                        )
                        for u in sightmap_units:
                            if u.bedrooms == 2:
                                results.append(u)

                    if not results and not self.last_sightmap_api_verified:
                        soup = BeautifulSoup(content, "html.parser")
                        results.extend(self._parse_avail_unit_rows(soup, final_url))
                        results.extend(self._parse_embedded_scripts(soup, final_url))
                        if not results:
                            results.extend(self._parse_floorplan_cards(soup, final_url))
                finally:
                    await browser.close()
        except RuntimeError:
            raise
        except Exception as exc:
            logger.debug(
                "RentCafe Playwright fallback error for %s: %s",
                self.building.name,
                exc,
            )

        return results

    def _parse_avail_unit_rows(
        self, soup: BeautifulSoup, page_url: str
    ) -> List[ScrapedUnitPayload]:
        """Parse standard RentCafe `availableunits.aspx` table rows (`tr.AvailUnitRow`)."""
        results: List[ScrapedUnitPayload] = []
        rows = soup.select("tr.AvailUnitRow, tr[data-unit-id], .unit-row, .avail-unit-row")

        for row in rows:
            unit_cell = (
                row.select_one("[data-label='Apartment']")
                or row.select_one(".td-card-name")
                or row.select_one(".unit-number")
            )
            if not unit_cell:
                continue
            unit_number = sanitize_unit_number(unit_cell.get_text(" ", strip=True))
            if not unit_number or unit_number == "UNKNOWN":
                continue

            row_text = row.get_text(" ", strip=True)
            beds, baths = self._extract_beds_baths(row, row_text)
            if beds != 2:
                continue

            sqft_cell = row.select_one("[data-label*='Sq'], .td-card-sqft, .sqft")
            sqft = self._extract_sqft(
                sqft_cell.get_text(" ", strip=True) if sqft_cell else row_text
            )

            rent_cell = row.select_one("[data-label*='Rent'], .td-card-rent, .rent")
            rent = parse_currency(
                rent_cell.get_text(" ", strip=True) if rent_cell else row_text
            )
            if not is_valid_rent(rent):
                self.last_skipped_unpriced_count += 1
                logger.info(
                    "Skipping unpriced/placeholder RentCafe row for %s: unit=%s rent=%r",
                    self.building.name,
                    unit_number,
                    rent,
                )
                continue

            avail_cell = row.select_one(
                "[data-label*='Available'], [data-label*='Date'], .td-card-available, .available-date"
            )
            avail_raw = avail_cell.get_text(" ", strip=True) if avail_cell else None

            fp_cell = row.select_one(
                "[data-label*='Floor Plan'], .floorplan-name, .fp-name"
            )
            floorplan_name = (
                fp_cell.get_text(" ", strip=True) if fp_cell else None
            )

            special_cell = row.select_one("[data-label*='Special'], .specials-text")
            concession = (
                special_cell.get_text(" ", strip=True) if special_cell else None
            )

            link_el = row.select_one("a[href]")
            direct_url = (
                urljoin(page_url, str(link_el["href"]))
                if link_el and link_el.get("href") and not str(link_el["href"]).startswith("javascript")
                else page_url
            )

            net_rent = self._compute_net_effective(rent, concession)

            results.append(
                ScrapedUnitPayload(
                    unit_number=unit_number,
                    layout=format_layout_label(beds, baths),
                    bedrooms=beds,
                    bathrooms=baths,
                    sqft=sqft,
                    rent_monthly=rent,
                    gross_rent=rent,
                    net_effective_rent=net_rent,
                    concession_notes=concession,
                    available_date=parse_available_date(avail_raw),
                    floorplan_name=floorplan_name,
                    direct_url=direct_url,
                )
            )

        return results

    def _parse_floorplan_cards(
        self, soup: BeautifulSoup, page_url: str
    ) -> List[ScrapedUnitPayload]:
        """Parse RentCafe floorplan cards (`.fp-card`, `.floorplan-card`, `[data-beds]`)."""
        results: List[ScrapedUnitPayload] = []
        cards = soup.select(
            ".fp-card, a.floorplan-card, div.floorplan-card, .floorplan-item, [data-selenium-id*='floorplan'], .fp-details"
        )
        for idx, card in enumerate(cards, start=1):
            card_text = card.get_text(" ", strip=True)
            beds, baths = self._extract_beds_baths(card, card_text)
            if beds != 2:
                continue

            title_el = card.select_one(
                ".floorplan-card-info-title, h2, h3, h4, .fp-name, .floorplan-title, .title, [class*='title'], [class*='name'], [class*='selection-copy']"
            )
            fp_name = title_el.get_text(" ", strip=True) if title_el else f"2BR-{idx}"
            unit_num = sanitize_unit_number(fp_name)
            if not unit_num or unit_num == "unknown":
                unit_num = f"2br-{idx}"

            sqft = self._extract_sqft(card_text)
            rent = parse_currency(card_text)
            if not is_valid_rent(rent):
                self.last_skipped_unpriced_count += 1
                logger.info(
                    "Skipping unpriced/placeholder RentCafe floorplan card for %s: unit=%s floorplan=%r rent=%r",
                    self.building.name,
                    unit_num,
                    fp_name,
                    rent,
                )
                continue

            results.append(
                ScrapedUnitPayload(
                    unit_number=unit_num,
                    layout=format_layout_label(beds, baths),
                    bedrooms=beds,
                    bathrooms=baths,
                    sqft=sqft,
                    rent_monthly=rent,
                    gross_rent=rent,
                    net_effective_rent=rent,
                    available_date=parse_available_date(card_text),
                    floorplan_name=fp_name,
                    direct_url=page_url,
                )
            )
        return results

    def _parse_embedded_scripts(
        self, soup: BeautifulSoup, page_url: str
    ) -> List[ScrapedUnitPayload]:
        """Extract units from embedded `<script type="application/ld+json">` or inline JSON."""
        results: List[ScrapedUnitPayload] = []
        for script in soup.find_all("script"):
            raw_script = (script.string or "").strip()
            if not raw_script:
                continue

            if script.get("type") == "application/ld+json":
                results.extend(self._parse_json_string(raw_script, page_url))
                continue

            # Look for embedded JSON arrays assigned to variables
            for match in re.finditer(
                r"(?:availableUnits|floorPlans|unitsData)\s*=\s*(\[[\s\S]*?\]);",
                raw_script,
            ):
                results.extend(self._parse_json_string(match.group(1), page_url))

            # SecureCafe inline JS `var pageData = { ... floorplans: [ ... ] };`
            if "pageData" in raw_script and "floorplans" in raw_script:
                results.extend(self._parse_securecafe_pagedata(raw_script, page_url))

        return results

    def _parse_securecafe_pagedata(
        self, raw_script: str, page_url: str
    ) -> List[ScrapedUnitPayload]:
        """
        Parse SecureCafe/RentCafe inline JS `var pageData = { ... floorplans: [ ... ] };`.
        Uses brace-balanced object extraction because JS object keys are unquoted.
        """
        if re.search(r"\b(?:disablePricing|UseCallForPricing)\s*:\s*true\b", raw_script):
            return []

        fp_start_match = re.search(
            r"\bvar\s+pageData\s*=\s*\{[\s\S]*?\bfloorplans\s*:\s*\[",
            raw_script,
        )
        if not fp_start_match:
            return []

        # Extract the top-level `[ ... ]` array for `floorplans` using bracket balancing
        idx = fp_start_match.end() - 1  # points to '['
        depth = 0
        in_str: Optional[str] = None
        escape = False
        array_end = -1
        for pos in range(idx, len(raw_script)):
            ch = raw_script[pos]
            if escape:
                escape = False
                continue
            if in_str:
                if ch == "\\":
                    escape = True
                elif ch == in_str:
                    in_str = None
                continue
            if ch in ("'", '"'):
                in_str = ch
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    array_end = pos
                    break

        if array_end == -1:
            return []

        fp_array_src = raw_script[idx + 1 : array_end]

        # Extract each top-level `{ ... }` object inside `floorplans`
        obj_blocks: List[str] = []
        depth = 0
        in_str = None
        escape = False
        obj_start = -1
        for pos, ch in enumerate(fp_array_src):
            if escape:
                escape = False
                continue
            if in_str:
                if ch == "\\":
                    escape = True
                elif ch == in_str:
                    in_str = None
                continue
            if ch in ("'", '"'):
                in_str = ch
            elif ch == "{":
                if depth == 0:
                    obj_start = pos
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0 and obj_start != -1:
                    obj_blocks.append(fp_array_src[obj_start : pos + 1])
                    obj_start = -1

        results: List[ScrapedUnitPayload] = []
        for block in obj_blocks:
            beds_m = re.search(r"\bbeds\s*:\s*(\d+)", block)
            if not beds_m or int(beds_m.group(1)) != 2:
                continue

            name_m = re.search(r'\bname\s*:\s*"([^"]+)"', block)
            fp_name = name_m.group(1).strip() if name_m else None
            if not fp_name:
                continue
            unit_num = sanitize_unit_number(fp_name)
            if not unit_num or unit_num == "unknown":
                continue

            fully_occ_m = re.search(r"\bisFullyOccupied\s*:\s*(\d+)", block)
            if fully_occ_m and int(fully_occ_m.group(1)) == 1:
                continue

            display_m = re.search(r'\bdisplay\s*:\s*"([^"]*)"', block)
            display_val = (display_m.group(1) if display_m else "").strip().lower()
            if display_val in {"call", "waitlist", "contact1", "contact2"}:
                self.last_skipped_unpriced_count += 1
                continue

            baths_m = re.search(r"\bbaths\s*:\s*([0-9]+(?:\.[0-9]+)?)", block)
            baths = float(baths_m.group(1)) if baths_m else 2.0

            sqft_m = re.search(r'\bsqft\s*:\s*"?([0-9,]+)"?', block)
            sqft: Optional[int] = None
            if sqft_m:
                try:
                    sqft = int(sqft_m.group(1).replace(",", ""))
                except ValueError:
                    sqft = None

            low_m = re.search(r"\blowPrice\s*:\s*([0-9]+(?:\.[0-9]+)?)", block)
            tile_m = re.search(r'\btilePrice\s*:\s*"([^"]+)"', block)
            rent = parse_currency(float(low_m.group(1))) if low_m else None
            if not is_valid_rent(rent) and tile_m:
                rent = parse_currency(tile_m.group(1))

            if not is_valid_rent(rent):
                self.last_skipped_unpriced_count += 1
                logger.info(
                    "Skipping unpriced/placeholder SecureCafe pageData floorplan for %s: unit=%s floorplan=%r rent=%r",
                    self.building.name,
                    unit_num,
                    fp_name,
                    rent,
                )
                continue

            avail_m = re.search(r'\bavailableDate\s*:\s*"([^"]+)"', block)
            avail_raw = avail_m.group(1) if avail_m else None

            url_m = re.search(r'\bavailableUnitsURL\s*:\s*"([^"]+)"', block)
            direct_url = page_url
            if url_m:
                raw_href = url_m.group(1)
                href_match = re.search(r"https?://[^'\"\\]+", raw_href)
                if href_match:
                    direct_url = href_match.group(0)

            results.append(
                ScrapedUnitPayload(
                    unit_number=unit_num,
                    layout=format_layout_label(2, baths),
                    bedrooms=2,
                    bathrooms=baths,
                    sqft=sqft,
                    rent_monthly=rent,
                    gross_rent=rent,
                    net_effective_rent=rent,
                    available_date=parse_available_date(avail_raw),
                    floorplan_name=fp_name,
                    direct_url=direct_url,
                )
            )

        return results

    def _parse_json_string(
        self, raw_json: str, page_url: str
    ) -> List[ScrapedUnitPayload]:
        """Parse a JSON string containing unit or floorplan objects."""
        try:
            parsed = json.loads(raw_json)
        except (ValueError, TypeError):
            return []

        records: List[Dict[str, Any]] = []
        if isinstance(parsed, list):
            records = [item for item in parsed if isinstance(item, dict)]
        elif isinstance(parsed, dict):
            for key in ("units", "availableUnits", "floorplans", "FloorPlans", "data"):
                val = parsed.get(key)
                if isinstance(val, list):
                    records.extend(item for item in val if isinstance(item, dict))

        units: List[ScrapedUnitPayload] = []
        for item in records:
            payload = self._dict_to_payload(item, page_url)
            if payload and payload.bedrooms == 2:
                units.append(payload)
        return units

    def _dict_to_payload(
        self, item: Dict[str, Any], default_url: str
    ) -> Optional[ScrapedUnitPayload]:
        """Convert a raw dictionary from parsed JSON into `ScrapedUnitPayload`."""
        raw_unit = (
            item.get("unit_number")
            or item.get("UnitNumber")
            or item.get("ApartmentName")
            or item.get("unitNumber")
            or item.get("unit")
            or item.get("name")
        )
        if not raw_unit:
            return None

        beds_raw = (
            item.get("bedrooms")
            or item.get("Beds")
            or item.get("beds")
            or item.get("Bedrooms")
        )
        try:
            beds = int(float(beds_raw)) if beds_raw is not None else 0
        except (ValueError, TypeError):
            beds = 2 if "2" in str(beds_raw) else 0

        if beds != 2:
            return None

        baths_raw = (
            item.get("bathrooms")
            or item.get("Baths")
            or item.get("baths")
            or item.get("Bathrooms")
            or 2.0
        )
        try:
            baths = float(baths_raw)
        except (ValueError, TypeError):
            baths = 2.0

        sqft_raw = (
            item.get("sqft")
            or item.get("SqFt")
            or item.get("MinimumSQFT")
            or item.get("squareFeet")
        )
        try:
            sqft = int(float(str(sqft_raw).replace(",", ""))) if sqft_raw else None
        except (ValueError, TypeError):
            sqft = None

        rent = parse_currency(
            item.get("rent_monthly")
            or item.get("MinimumRent")
            or item.get("Rent")
            or item.get("rent")
            or item.get("price")
        )
        if not is_valid_rent(rent):
            self.last_skipped_unpriced_count += 1
            logger.info(
                "Skipping unpriced/placeholder RentCafe JSON unit for %s: unit=%s rent=%r",
                self.building.name,
                sanitize_unit_number(raw_unit),
                rent,
            )
            return None
        gross_rent = parse_currency(item.get("gross_rent")) or rent
        concession = item.get("concession_notes") or item.get("Specials")
        net_rent = (
            parse_currency(item.get("net_effective_rent"))
            or self._compute_net_effective(rent, concession)
        )
        avail_raw = (
            item.get("available_date")
            or item.get("AvailableDate")
            or item.get("availableDate")
            or item.get("DateAvailable")
        )
        floorplan_name = (
            item.get("floorplan_name")
            or item.get("FloorplanName")
            or item.get("floorplanName")
        )
        direct_url = str(
            item.get("direct_url")
            or item.get("ApplyOnlineURL")
            or item.get("url")
            or default_url
        )

        return ScrapedUnitPayload(
            unit_number=sanitize_unit_number(raw_unit),
            layout=item.get("layout") or format_layout_label(beds, baths),
            bedrooms=beds,
            bathrooms=baths,
            sqft=sqft,
            rent_monthly=rent,
            gross_rent=gross_rent,
            net_effective_rent=net_rent,
            concession_notes=concession,
            available_date=parse_available_date(avail_raw),
            floorplan_name=floorplan_name,
            direct_url=direct_url,
        )

    @staticmethod
    def _extract_beds_baths(tag: Any, text: str) -> tuple[int, float]:
        """Extract bedroom and bathroom counts from data attributes or text."""
        beds: Optional[int] = None
        baths: float = 2.0

        for attr in ("data-beds", "data-bedrooms"):
            if tag and tag.has_attr(attr):
                try:
                    beds = int(float(tag[attr]))
                except (ValueError, TypeError):
                    pass

        for attr in ("data-baths", "data-bathrooms"):
            if tag and tag.has_attr(attr):
                try:
                    baths = float(tag[attr])
                except (ValueError, TypeError):
                    pass

        if beds is None:
            bed_match = re.search(
                r"\b(\d)\s*(?:beds?|bedrooms?|br|bd)\b", text, flags=re.IGNORECASE
            )
            beds = int(bed_match.group(1)) if bed_match else 0

        bath_match = re.search(
            r"\b(\d(?:\.\d)?)\s*(?:baths?|bathrooms?|ba)\b", text, flags=re.IGNORECASE
        )
        if bath_match:
            try:
                baths = float(bath_match.group(1))
            except ValueError:
                pass

        return beds, baths

    @staticmethod
    def _extract_sqft(text: str) -> Optional[int]:
        """Extract square footage from a text snippet."""
        match = re.search(
            r"\b([0-9]{1,2},?[0-9]{3}|[5-9][0-9]{2})\s*(?:sq\.?\s*ft\.?|sf|square\s*feet)\b",
            text,
            flags=re.IGNORECASE,
        )
        if not match:
            return None
        try:
            return int(match.group(1).replace(",", ""))
        except ValueError:
            return None

    @staticmethod
    def _compute_net_effective(
        rent: Optional[float], concession: Optional[str]
    ) -> Optional[float]:
        """Calculate net effective rent when a 'N month(s) free on M-month lease' concession is present."""
        if rent is None:
            return None
        if not concession:
            return rent
        match = re.search(
            r"(\d+(?:\.\d+)?)\s*months?\s*free(?:\s*on\s*(?:a\s*)?(\d+)[\-\s]*month)?",
            concession,
            flags=re.IGNORECASE,
        )
        if not match:
            return rent
        free_months = float(match.group(1))
        lease_term = float(match.group(2)) if match.group(2) else 13.0
        if 0 < free_months < lease_term:
            return round(rent * ((lease_term - free_months) / lease_term), 2)
        return rent

