"""
RealPage scraper engine (`RealPageEngine`) for Westchester Rentals.

Targets RealPage-backed luxury buildings:
- The Millennia (`the-millennia`)
- The Mason Mamaroneck (`the-mason-mamaroneck`)
- The Leaf (`the-leaf-new-rochelle`)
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


class RealPageEngine(BaseScraperEngine):
    """
    Scraper engine for RealPage Online Leasing & SightMap-backed property portals.
    """

    engine_name: str = "realpage"

    CANDIDATE_PATHS = (
        "",
        "availability",
        "details",
        "floor-plans",
        "floorplans",
    )

    async def fetch_raw(self) -> Dict[str, Any]:
        """Fetch RealPage floorplan and availability endpoints via `httpx.AsyncClient`."""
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
                        pages.append(
                            {
                                "url": str(resp.url),
                                "body": resp.text,
                            }
                        )
                except httpx.HTTPError as exc:
                    logger.debug("RealPage HTTP error for %s: %s", target_url, exc)

        return {"building_slug": self.building.slug, "pages": pages}

    async def parse_units(
        self, raw_payload: str | Dict[str, Any]
    ) -> List[ScrapedUnitPayload]:
        """
        Parse RealPage dynamic floorplan JSON, SightMap widgets, AppFolio listings, or rendered DOM for 2BR units.
        Returns an empty list [] if no live units are found; never uses synthetic baselines.
        """
        pages: List[Dict[str, str]] = []
        if isinstance(raw_payload, str):
            pages = [{"url": self.building.website_url, "body": raw_payload}]
        elif isinstance(raw_payload, dict):
            pages = raw_payload.get("pages", [])

        seen_units: Dict[str, ScrapedUnitPayload] = {}
        knock_api_verified = False

        async with httpx.AsyncClient(headers=DEFAULT_HEADERS, follow_redirects=True, timeout=10.0) as client:
            # 1. Check for AppFolio listings (e.g. The Millennia via librettreg.appfolio.com)
            if self.building.slug == "the-millennia" or any(
                "appfolio" in (p.get("body") or "").lower() for p in pages
            ):
                appfolio_units = await self._fetch_appfolio_units(client)
                for unit in appfolio_units:
                    if unit.bedrooms == 2:
                        seen_units[unit.unit_number] = unit

            # 1b-2. Check authoritative unit APIs (Knock Doorway & SightMap) across all pages first
            knock_checked_communities: Set[str] = set()
            knock_checked_properties: Set[str] = set()

            for page in pages:
                page_url = page.get("url") or self.building.website_url
                body = page.get("body") or ""

                if body and any(
                    tok in body.lower()
                    for tok in ("doorway.knck.io", "knockdoorway", "knockrentals.com")
                ):
                    knock_units, verified = await self._fetch_knock_doorway_units(
                        client,
                        body,
                        page_url,
                        checked_communities=knock_checked_communities,
                        checked_properties=knock_checked_properties,
                    )
                    if verified:
                        knock_api_verified = True
                    for unit in knock_units:
                        if unit.bedrooms == 2:
                            seen_units[unit.unit_number] = unit

                # 2. Check for SightMap widgets
                if "sightmap.com" in body or "sightmap.com" in page_url:
                    sightmap_units = await self.fetch_sightmap_with_tracking(
                        client, body or page_url, self.building.website_url
                    )
                    for unit in sightmap_units:
                        if unit.bedrooms == 2:
                            seen_units[unit.unit_number] = unit

            # 3-4. Fall back to embedded scripts / DOM floorplan cards only when unit APIs did not verify inventory
            if not self.last_sightmap_api_verified and not knock_api_verified:
                for page in pages:
                    page_url = page.get("url") or self.building.website_url
                    body = page.get("body") or ""
                    if not body:
                        continue

                    soup = BeautifulSoup(body, "html.parser")

                    # 3. Inspect embedded JSON / Next.js / RealPage state scripts
                    for unit in self._parse_realpage_scripts(soup, page_url):
                        if unit.bedrooms == 2:
                            seen_units[unit.unit_number] = unit

                    # 4. Inspect DOM unit / floorplan cards only if structured sources yielded 0 units
                    if not seen_units:
                        for unit in self._parse_dom_cards(soup, page_url):
                            if unit.bedrooms == 2 and unit.unit_number not in seen_units:
                                seen_units[unit.unit_number] = unit

            # 4b. Direct SightMap fallback if property site stripped/blocked the embed
            if not seen_units and not self.last_sightmap_api_verified:
                fallback_units = await self.fetch_configured_sightmap_fallback(client)
                for unit in fallback_units:
                    if unit.bedrooms == 2:
                        seen_units[unit.unit_number] = unit

        # 5. Fallback to Playwright with asset blocking and accordion expansion if 0 units
        if not seen_units and not self.last_sightmap_api_verified and not knock_api_verified:
            logger.info(
                "Static RealPage parsing found 0 units for %s; attempting Playwright render with asset blocking...",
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

                    if not results and not self.last_sightmap_api_verified:
                        soup = BeautifulSoup(content, "html.parser")
                        results.extend(self._parse_realpage_scripts(soup, final_url))
                        if not results:
                            results.extend(self._parse_dom_cards(soup, final_url))
                finally:
                    await browser.close()
        except RuntimeError:
            raise
        except Exception as exc:
            logger.debug(
                "RealPage Playwright fallback error for %s: %s",
                self.building.name,
                exc,
            )

        return results

    async def _fetch_appfolio_units(
        self, client: httpx.AsyncClient, property_group: str = "The Millennia"
    ) -> List[ScrapedUnitPayload]:
        """Query AppFolio property manager endpoint for luxury properties like The Millennia."""
        results: List[ScrapedUnitPayload] = []
        appfolio_url = f"https://librettreg.appfolio.com/listings?filters[property_list]={property_group}"
        try:
            resp = await client.get(appfolio_url, timeout=10.0)
            if resp.status_code != 200:
                return results

            if has_valid_portal_markup(resp.text) or "appfolio" in resp.text.lower():
                self.last_portal_verified = True

            soup = BeautifulSoup(resp.text, "html.parser")
            for item in soup.select(".listing-item"):
                text = item.get_text(" ", strip=True)
                if not re.search(r"\b2\s*(?:bd|bed|bedroom)\b", text, re.I):
                    continue

                addr_el = item.select_one(".js-listing-address, .listing-address, .address")
                addr_text = addr_el.get_text(" ", strip=True) if addr_el else text

                unit_match = re.search(r",\s*([0-9]{1,4}[A-Za-z]?)\s*,", addr_text) or re.search(
                    r"(?:,\s*|\bUnit\s*|\bApt\s*#?)([0-9]{1,4}[A-Za-z]?)", addr_text
                )
                unit_num = sanitize_unit_number(unit_match.group(1)) if unit_match else None
                if not unit_num or unit_num == "UNKNOWN":
                    continue

                rent = parse_currency(text)
                if not is_valid_rent(rent):
                    self.last_skipped_unpriced_count += 1
                    logger.info(
                        "Skipping unpriced/placeholder AppFolio unit for %s: unit=%s rent=%r",
                        self.building.name,
                        unit_num,
                        rent,
                    )
                    continue

                bath_match = re.search(r"\b([1-3](?:\.5)?)\s*ba(?:th)?\b", text, re.I)
                baths = float(bath_match.group(1)) if bath_match else 2.0

                sqft_match = re.search(
                    r"(?:Square Feet\s*|sq\.?\s*ft\.?\s*|sf\s*)([0-9]{1,2},?[0-9]{3}|[7-9][0-9]{2})",
                    text,
                    re.I,
                )
                sqft = int(sqft_match.group(1).replace(",", "")) if sqft_match else None

                title_el = item.select_one(".listing-title, .header, h2, h3")
                fp_name = title_el.get_text(" ", strip=True) if title_el else "2BR Layout"

                detail_link = item.select_one("a[href*='/listings/detail/']")
                listing_url = (
                    urljoin("https://librettreg.appfolio.com", detail_link.get("href"))
                    if detail_link
                    else self.building.website_url
                )

                avail_date = parse_available_date(text)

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
                        available_date=avail_date,
                        floorplan_name=fp_name,
                        direct_url=listing_url,
                    )
                )
        except Exception as exc:
            logger.debug("Failed parsing AppFolio listings for %s: %s", property_group, exc)

        return results

    async def _fetch_knock_doorway_units(
        self,
        client: httpx.AsyncClient,
        html: str,
        page_url: str,
        checked_communities: Optional[Set[str]] = None,
        checked_properties: Optional[Set[str]] = None,
    ) -> tuple[List[ScrapedUnitPayload], bool]:
        """
        Discover and query Knock Doorway (`doorway-api.knockrentals.com`) live RealPage-synced
        unit feeds embedded in property websites (e.g. The Illustrator).
        """
        results: List[ScrapedUnitPayload] = []
        api_verified = False
        seen_comm = checked_communities if checked_communities is not None else set()
        seen_prop = checked_properties if checked_properties is not None else set()

        def _extract_ids(text: str) -> tuple[List[str], List[str]]:
            ws = r"(?:\s|\\[nrt])*"
            q = r"\\?['\"]"
            comm_ids = re.findall(
                rf"knockDoorway\.init\({ws}{q}[^'\"\\]+{q}{ws},{ws}{q}community{q}{ws},{ws}{q}([a-fA-F0-9]{{8,32}}){q}",
                text,
            )
            comm_ids.extend(
                re.findall(
                    r"doorway-api\.knockrentals\.com/v1/property/community/([a-fA-F0-9]{8,32})",
                    text,
                )
            )
            prop_ids = re.findall(
                r"doorway-api\.knockrentals\.com/v1/property/(\d+)(?:/units)?\b",
                text,
            )
            return list(dict.fromkeys(comm_ids)), list(dict.fromkeys(prop_ids))

        community_ids, property_ids = _extract_ids(html)

        # Next.js / SPA sites frequently keep `window.knockDoorway.init(...)` inside `_app-*.js`
        if not community_ids and not property_ids:
            soup = BeautifulSoup(html, "html.parser")
            candidate_scripts: List[str] = []
            for script_tag in soup.find_all("script", src=True):
                src = str(script_tag["src"]).strip()
                if not src:
                    continue
                lower_src = src.lower()
                if any(
                    hint in lower_src
                    for hint in ("_app-", "/pages/_app", "knock", "doorway", "availability-")
                ):
                    full_src = urljoin(page_url, src)
                    if full_src not in candidate_scripts:
                        candidate_scripts.append(full_src)

            for script_url in candidate_scripts[:5]:
                try:
                    sr = await client.get(script_url, timeout=10.0)
                    if sr.status_code == 200 and sr.text:
                        c_ids, p_ids = _extract_ids(sr.text)
                        for cid in c_ids:
                            if cid not in community_ids:
                                community_ids.append(cid)
                        for pid in p_ids:
                            if pid not in property_ids:
                                property_ids.append(pid)
                        if community_ids or property_ids:
                            break
                except httpx.HTTPError as exc:
                    logger.debug(
                        "Failed fetching script %s for Knock discovery: %s",
                        script_url,
                        exc,
                    )

        property_meta: Dict[str, Dict[str, Optional[str]]] = {}

        for cid in community_ids:
            if cid in seen_comm:
                continue
            seen_comm.add(cid)
            try:
                resp = await client.get(
                    f"https://doorway-api.knockrentals.com/v1/property/community/{cid}",
                    timeout=10.0,
                )
                if resp.status_code != 200:
                    continue
                prop = (resp.json() or {}).get("property") or {}
                pid = prop.get("id")
                if pid is None:
                    continue
                pid_str = str(pid)
                if pid_str not in property_ids:
                    property_ids.append(pid_str)
                leasing = (prop.get("data") or {}).get("leasing") or {}
                special = (leasing.get("terms") or {}).get("leasingSpecial")
                apply_link = (leasing.get("application") or {}).get("link")
                property_meta[pid_str] = {
                    "special": str(special).strip() if special else None,
                    "apply_url": str(apply_link).strip() if apply_link else None,
                }
            except Exception as exc:
                logger.debug("Failed Knock community lookup %s: %s", cid, exc)

        for pid_str in property_ids:
            if pid_str in seen_prop:
                continue
            seen_prop.add(pid_str)
            try:
                resp = await client.get(
                    f"https://doorway-api.knockrentals.com/v1/property/{pid_str}/units",
                    timeout=10.0,
                )
                if resp.status_code != 200:
                    continue
                payload = resp.json() or {}
                units_data = payload.get("units_data") or {}
                raw_units = units_data.get("units")
                if not isinstance(raw_units, list):
                    continue

                api_verified = True
                self.last_portal_verified = True

                layouts_by_id: Dict[str, Dict[str, Any]] = {}
                for layout in units_data.get("layouts") or []:
                    if isinstance(layout, dict) and layout.get("id"):
                        layouts_by_id[str(layout["id"])] = layout

                meta = property_meta.get(pid_str, {})
                direct_url = meta.get("apply_url") or self.building.website_url
                concession_notes = meta.get("special")

                for u in raw_units:
                    if not isinstance(u, dict):
                        continue
                    if (
                        u.get("deletedAt") is not None
                        or u.get("hidden") is True
                        or u.get("leased") is True
                        or u.get("available") is False
                    ):
                        continue

                    layout_obj = layouts_by_id.get(str(u.get("layoutId") or ""), {})
                    beds_raw = (
                        u.get("bedrooms")
                        if u.get("bedrooms") is not None
                        else layout_obj.get("bedrooms")
                    )
                    try:
                        beds = int(float(beds_raw)) if beds_raw is not None else 0
                    except (ValueError, TypeError):
                        beds = 0
                    if beds != 2:
                        continue

                    unit_num = sanitize_unit_number(u.get("name"))
                    if not unit_num or unit_num == "unknown":
                        continue

                    rent = parse_currency(
                        u.get("displayPrice")
                        or u.get("price")
                        or u.get("knockPrice")
                    )
                    if not is_valid_rent(rent):
                        self.last_skipped_unpriced_count += 1
                        logger.info(
                            "Skipping unpriced/placeholder Knock unit for %s: unit=%s rent=%r",
                            self.building.name,
                            unit_num,
                            rent,
                        )
                        continue

                    baths_raw = (
                        u.get("bathrooms")
                        if u.get("bathrooms") is not None
                        else layout_obj.get("bathrooms")
                    )
                    try:
                        baths = float(baths_raw) if baths_raw is not None else 2.0
                    except (ValueError, TypeError):
                        baths = 2.0

                    sqft_raw = u.get("area") or layout_obj.get("area")
                    try:
                        sqft = int(float(sqft_raw)) if sqft_raw else None
                    except (ValueError, TypeError):
                        sqft = None

                    fp_name = u.get("layoutName") or layout_obj.get("name") or "2BR Layout"
                    avail_date = parse_available_date(u.get("availableOn"))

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
                            concession_notes=concession_notes,
                            available_date=avail_date,
                            floorplan_name=str(fp_name),
                            direct_url=direct_url,
                        )
                    )
            except Exception as exc:
                logger.debug(
                    "Failed parsing Knock Doorway units for %s (property=%s): %s",
                    self.building.name,
                    pid_str,
                    exc,
                )

        return results, api_verified

    def _parse_realpage_scripts(
        self, soup: BeautifulSoup, page_url: str
    ) -> List[ScrapedUnitPayload]:
        """Extract 2BR units from RealPage / Next.js / JSON-LD `<script>` tags."""
        results: List[ScrapedUnitPayload] = []
        for script in soup.find_all("script"):
            raw = (script.string or "").strip()
            if not raw:
                continue

            if script.get("id") == "__NEXT_DATA__" or script.get("type") == "application/json":
                results.extend(self._extract_from_json_blob(raw, page_url))
                continue

            for match in re.finditer(
                r"(?:units|floorplans|inventory)\s*:\s*(\[[\s\S]*?\])", raw
            ):
                results.extend(self._extract_from_json_blob(match.group(1), page_url))

        return results

    def _extract_from_json_blob(
        self, raw_json: str, page_url: str
    ) -> List[ScrapedUnitPayload]:
        """Recursively scan parsed JSON for RealPage unit dicts."""
        try:
            data = json.loads(raw_json)
        except (ValueError, TypeError):
            return []

        candidates: List[Dict[str, Any]] = []

        def _walk(node: Any) -> None:
            if isinstance(node, dict):
                if any(
                    k in node
                    for k in ("unitNumber", "unit_number", "aptNumber", "floorPlanName")
                ) and any(
                    k in node for k in ("rent", "price", "rent_monthly", "effectiveRent")
                ):
                    candidates.append(node)
                for val in node.values():
                    _walk(val)
            elif isinstance(node, list):
                for item in node:
                    _walk(item)

        _walk(data)

        units: List[ScrapedUnitPayload] = []
        for item in candidates:
            payload = self._normalize_record(item, page_url)
            if payload and payload.bedrooms == 2:
                units.append(payload)
        return units

    def _parse_dom_cards(
        self, soup: BeautifulSoup, page_url: str
    ) -> List[ScrapedUnitPayload]:
        """Parse RealPage DOM listing cards for 2BR units."""
        results: List[ScrapedUnitPayload] = []
        cards = soup.select(
            ".unit-card, .fp-card, .floor-plan-card, .apartment-card, [data-beds='2'], [class*='floorplan'], [class*='layout'], .fl-module, .elementor-widget-wrap"
        )
        for idx, card in enumerate(cards, start=1):
            text = card.get_text(" ", strip=True)
            bed_match = re.search(
                r"\b2\s*(?:bed|bedroom|br)\b", text, flags=re.IGNORECASE
            )
            if not bed_match and card.get("data-beds") != "2":
                continue

            unit_el = card.select_one(
                ".unit-number, .unit-name, .fp-title, h2, h3, h4, .title, [class*='title'], [class*='name']"
            )
            unit_title = unit_el.get_text(" ", strip=True) if unit_el else f"2BR-{idx}"
            unit_number = sanitize_unit_number(unit_title)
            if not unit_number or unit_number == "unknown" or len(unit_number) > 8 or any(w in unit_number for w in ("bedroom", "average", "size", "floorplan")):
                unit_number = f"2br-fp{idx}"

            bath_match = re.search(
                r"\b(\d(?:\.\d)?)\s*(?:bath|ba)\b", text, flags=re.IGNORECASE
            )
            baths = float(bath_match.group(1)) if bath_match else 2.0

            sqft_match = re.search(
                r"\b([0-9]{1,2},?[0-9]{3}|[6-9][0-9]{2})\s*(?:sq\.?\s*ft\.?|sf)\b",
                text,
                flags=re.IGNORECASE,
            )
            sqft = (
                int(sqft_match.group(1).replace(",", "")) if sqft_match else None
            )
            rent = parse_currency(text)
            if not is_valid_rent(rent):
                self.last_skipped_unpriced_count += 1
                logger.info(
                    "Skipping unpriced/placeholder RealPage DOM floorplan for %s: unit=%s title=%r rent=%r",
                    self.building.name,
                    unit_number,
                    unit_title,
                    rent,
                )
                continue

            # Look for direct apply/leasing links in the card
            apply_link = card.select_one("a[href*='onlineleasing.realpage.com'], a[href*='apply'], a[href*='lease']")
            direct_link = str(apply_link["href"]) if apply_link and apply_link.get("href") else page_url

            results.append(
                ScrapedUnitPayload(
                    unit_number=unit_number,
                    layout=format_layout_label(2, baths),
                    bedrooms=2,
                    bathrooms=baths,
                    sqft=sqft,
                    rent_monthly=rent,
                    gross_rent=rent,
                    net_effective_rent=rent,
                    available_date=parse_available_date(text),
                    floorplan_name=unit_title,
                    direct_url=direct_link,
                )
            )

        return results

    def _normalize_record(
        self, item: Dict[str, Any], default_url: str
    ) -> Optional[ScrapedUnitPayload]:
        """Normalize a RealPage dictionary into a `ScrapedUnitPayload`."""
        raw_unit = (
            item.get("unit_number")
            or item.get("unitNumber")
            or item.get("aptNumber")
            or item.get("name")
        )
        if not raw_unit:
            return None

        beds_raw = (
            item.get("bedrooms")
            or item.get("beds")
            or item.get("bedCount")
            or item.get("numberOfBedrooms")
        )
        try:
            beds = int(float(beds_raw)) if beds_raw is not None else 0
        except (ValueError, TypeError):
            beds = 2 if "2" in str(beds_raw) else 0

        if beds != 2:
            return None

        baths_raw = (
            item.get("bathrooms")
            or item.get("baths")
            or item.get("bathCount")
            or 2.0
        )
        try:
            baths = float(baths_raw)
        except (ValueError, TypeError):
            baths = 2.0

        sqft_raw = item.get("sqft") or item.get("squareFeet") or item.get("area")
        try:
            sqft = int(float(str(sqft_raw).replace(",", ""))) if sqft_raw else None
        except (ValueError, TypeError):
            sqft = None

        rent = parse_currency(
            item.get("rent_monthly")
            or item.get("rent")
            or item.get("baseRent")
            or item.get("price")
        )
        if not is_valid_rent(rent):
            self.last_skipped_unpriced_count += 1
            logger.info(
                "Skipping unpriced/placeholder RealPage JSON unit for %s: unit=%s rent=%r",
                self.building.name,
                sanitize_unit_number(raw_unit),
                rent,
            )
            return None
        gross = parse_currency(item.get("gross_rent")) or rent
        net = (
            parse_currency(item.get("net_effective_rent") or item.get("effectiveRent"))
            or rent
        )

        return ScrapedUnitPayload(
            unit_number=sanitize_unit_number(raw_unit),
            layout=item.get("layout") or format_layout_label(beds, baths),
            bedrooms=beds,
            bathrooms=baths,
            sqft=sqft,
            rent_monthly=rent,
            gross_rent=gross,
            net_effective_rent=net,
            concession_notes=item.get("concession_notes") or item.get("specials"),
            available_date=parse_available_date(
                item.get("available_date")
                or item.get("availableDate")
                or item.get("moveInDate")
            ),
            floorplan_name=(
                item.get("floorplan_name")
                or item.get("floorPlanName")
                or item.get("floorplan")
            ),
            direct_url=str(item.get("direct_url") or item.get("url") or default_url),
        )

