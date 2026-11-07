"""
Webhook Alert Dispatcher (`scraper/notifier.py`) for Westchester Rentals.

Supports Discord (`DISCORD_WEBHOOK_URL`) and Telegram (`TELEGRAM_BOT_TOKEN` +
`TELEGRAM_CHAT_ID`) notifications for `IS_NEW` and `PRICE_DROP` 2BR unit events,
highlighting units inside Zachary & Ima's April 15 - April 30, 2027 move-in window.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
import os
from typing import Any, Dict, List, Literal, Optional

import httpx

from scraper.config import BuildingTarget
from scraper.engines import ScrapedUnitPayload

logger = logging.getLogger(__name__)

DiffEventType = Literal["IS_NEW", "PRICE_DROP", "TARGET_WINDOW_MATCH"]

WEBHOOK_PACING_DELAY_SECONDS: float = 0.5


@dataclass
class UnitDiffEvent:
    """Represents a detected state change on a scraped 2BR apartment unit."""

    building: BuildingTarget
    unit: ScrapedUnitPayload
    events: List[DiffEventType] = field(default_factory=list)
    previous_rent: Optional[float] = None
    in_target_april_window: bool = False

    @property
    def should_notify(self) -> bool:
        """Alerts are triggered for `IS_NEW` or `PRICE_DROP` events."""
        return "IS_NEW" in self.events or "PRICE_DROP" in self.events


class WebhookNotifier:
    """
    Dispatches formatted apartment availability alerts to Discord and/or Telegram
    with a 0.5-second pacing delay between dispatches to avoid HTTP 429 rate limits.
    """

    def __init__(
        self,
        discord_webhook_url: Optional[str] = None,
        telegram_bot_token: Optional[str] = None,
        telegram_chat_id: Optional[str] = None,
        pacing_delay_seconds: float = WEBHOOK_PACING_DELAY_SECONDS,
    ) -> None:
        self.discord_webhook_url = (
            discord_webhook_url
            if discord_webhook_url is not None
            else os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
        )
        self.telegram_bot_token = (
            telegram_bot_token
            if telegram_bot_token is not None
            else os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        )
        self.telegram_chat_id = (
            telegram_chat_id
            if telegram_chat_id is not None
            else os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        )
        self.pacing_delay_seconds = pacing_delay_seconds

    @property
    def has_discord(self) -> bool:
        return bool(self.discord_webhook_url)

    @property
    def has_telegram(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    @property
    def is_configured(self) -> bool:
        return self.has_discord or self.has_telegram

    def build_discord_payload(self, event: UnitDiffEvent) -> Dict[str, Any]:
        """Construct a rich Discord webhook embed card for an `IS_NEW` or `PRICE_DROP` unit."""
        building = event.building
        unit = event.unit

        badges: List[str] = []
        if "IS_NEW" in event.events:
            badges.append("🆕 NEW 2BR LISTING")
        if "PRICE_DROP" in event.events:
            badges.append("📉 PRICE DROP")
        if event.in_target_april_window or "TARGET_WINDOW_MATCH" in event.events:
            badges.append("🎯 APRIL 15–30 WINDOW MATCH")

        headline = " • ".join(badges) if badges else "2BR Unit Update"

        rent_str = (
            f"${unit.rent_monthly:,.0f}/mo" if unit.rent_monthly else "Call for Rent"
        )
        if "PRICE_DROP" in event.events and event.previous_rent and unit.rent_monthly:
            delta = event.previous_rent - unit.rent_monthly
            rent_str = (
                f"${unit.rent_monthly:,.0f}/mo "
                f"(was ${event.previous_rent:,.0f}/mo, -${delta:,.0f})"
            )

        net_str = (
            f"${unit.net_effective_rent:,.0f}/mo"
            if unit.net_effective_rent
            else "N/A"
        )
        concession_str = unit.concession_notes or "None listed"
        sqft_str = f"{unit.sqft:,} sq ft" if unit.sqft else "N/A"

        if unit.available_date:
            avail_iso = unit.available_date.isoformat()
            avail_str = (
                f"🎯 **{avail_iso} (April 15–30 Target Window!)**"
                if event.in_target_april_window
                else avail_iso
            )
        else:
            avail_str = "Available Now / Flexible"

        color = 0x10B981 if event.in_target_april_window else (
            0x3B82F6 if "PRICE_DROP" in event.events else 0x6366F1
        )

        embed: Dict[str, Any] = {
            "title": f"{building.name} ({building.city}) — Unit #{unit.unit_number}",
            "url": unit.direct_url,
            "description": f"**{headline}**\n{building.address}",
            "color": color,
            "fields": [
                {
                    "name": "Layout & Floorplan",
                    "value": f"{unit.layout}"
                    + (f" ({unit.floorplan_name})" if unit.floorplan_name else ""),
                    "inline": True,
                },
                {
                    "name": "Square Footage",
                    "value": sqft_str,
                    "inline": True,
                },
                {
                    "name": "Availability Date",
                    "value": avail_str,
                    "inline": True,
                },
                {
                    "name": "Monthly Rent",
                    "value": rent_str,
                    "inline": True,
                },
                {
                    "name": "Net Effective & Concessions",
                    "value": f"Net: {net_str}\n{concession_str}",
                    "inline": True,
                },
                {
                    "name": "Metro-North Commute",
                    "value": (
                        f"🚆 {building.station} ({building.line})\n"
                        f"🚶 {building.walk_time_minutes} min walk • "
                        f"⏱️ {building.peak_commute_minutes} min to GCT"
                    ),
                    "inline": False,
                },
            ],
            "footer": {
                "text": f"Westchester Rentals Tracker • {building.pet_policy}",
            },
        }

        return {
            "username": "Westchester 2BR Alert Bot",
            "embeds": [embed],
        }

    def build_telegram_message(self, event: UnitDiffEvent) -> str:
        """Construct a formatted Telegram HTML message for an `IS_NEW` or `PRICE_DROP` unit."""
        building = event.building
        unit = event.unit

        tags: List[str] = []
        if "IS_NEW" in event.events:
            tags.append("🆕 <b>NEW 2BR LISTING</b>")
        if "PRICE_DROP" in event.events:
            tags.append("📉 <b>PRICE DROP</b>")
        if event.in_target_april_window or "TARGET_WINDOW_MATCH" in event.events:
            tags.append("🎯 <b>APRIL 15–30 TARGET WINDOW</b>")

        header = " | ".join(tags) if tags else "<b>2BR Update</b>"

        rent_str = (
            f"${unit.rent_monthly:,.0f}/mo" if unit.rent_monthly else "Call for Rent"
        )
        if "PRICE_DROP" in event.events and event.previous_rent and unit.rent_monthly:
            delta = event.previous_rent - unit.rent_monthly
            rent_str += f" (was ${event.previous_rent:,.0f}/mo, -${delta:,.0f})"

        net_str = (
            f"${unit.net_effective_rent:,.0f}/mo"
            if unit.net_effective_rent
            else "N/A"
        )
        concession_str = unit.concession_notes or "None"
        sqft_str = f"{unit.sqft:,} sq ft" if unit.sqft else "N/A"

        if unit.available_date:
            avail_str = unit.available_date.isoformat()
            if event.in_target_april_window:
                avail_str = f"🎯 <b>{avail_str} (Matches Apr 15–30 Window!)</b>"
        else:
            avail_str = "Available Now / Flexible"

        lines = [
            header,
            f"🏢 <b>{building.name}</b> ({building.city}) — <b>Unit #{unit.unit_number}</b>",
            f"📐 Layout: {unit.layout}"
            + (f" ({unit.floorplan_name})" if unit.floorplan_name else "")
            + f" • {sqft_str}",
            f"💰 Rent: <b>{rent_str}</b> (Net: {net_str})",
            f"🎁 Concessions: {concession_str}",
            f"📅 Available: {avail_str}",
            (
                f"🚆 Metro-North: {building.station} ({building.line}) — "
                f"{building.walk_time_minutes} min walk, {building.peak_commute_minutes} min to GCT"
            ),
            f"🔗 <a href=\"{unit.direct_url}\">View Listing / Apply Directly</a>",
        ]
        return "\n".join(lines)

    async def dispatch_events(
        self,
        events: List[UnitDiffEvent],
        dry_run: bool = False,
    ) -> int:
        """
        Dispatch all actionable (`IS_NEW` or `PRICE_DROP`) events to configured
        Discord and/or Telegram webhooks with a 0.5-second pacing delay between sends.
        """
        actionable = [ev for ev in events if ev.should_notify]
        if not actionable:
            return 0

        if dry_run:
            logger.info(
                "[DRY-RUN] Would dispatch %d webhook alert(s) (Discord=%s, Telegram=%s)",
                len(actionable),
                self.has_discord,
                self.has_telegram,
            )
            return len(actionable)

        if not self.is_configured:
            logger.info(
                "No webhook credentials configured (DISCORD_WEBHOOK_URL / TELEGRAM_BOT_TOKEN); "
                "skipping %d alert(s).",
                len(actionable),
            )
            return 0

        dispatched = 0
        async with httpx.AsyncClient(timeout=10.0) as client:
            for idx, event in enumerate(actionable):
                if idx > 0 and self.pacing_delay_seconds > 0:
                    await asyncio.sleep(self.pacing_delay_seconds)

                sent_any = False

                if self.has_discord:
                    discord_payload = self.build_discord_payload(event)
                    try:
                        resp = await client.post(
                            self.discord_webhook_url, json=discord_payload
                        )
                        if resp.status_code in (200, 204):
                            sent_any = True
                        else:
                            logger.warning(
                                "Discord webhook returned HTTP %s: %s",
                                resp.status_code,
                                resp.text[:200],
                            )
                    except httpx.HTTPError as exc:
                        logger.error("Failed to send Discord webhook: %s", exc)

                if self.has_telegram:
                    if sent_any and self.pacing_delay_seconds > 0:
                        await asyncio.sleep(self.pacing_delay_seconds)

                    tg_url = (
                        f"https://api.telegram.org/bot{self.telegram_bot_token}/sendMessage"
                    )
                    tg_payload = {
                        "chat_id": self.telegram_chat_id,
                        "text": self.build_telegram_message(event),
                        "parse_mode": "HTML",
                        "disable_web_page_preview": False,
                    }
                    try:
                        resp = await client.post(tg_url, json=tg_payload)
                        if resp.status_code == 200:
                            sent_any = True
                        else:
                            logger.warning(
                                "Telegram webhook returned HTTP %s: %s",
                                resp.status_code,
                                resp.text[:200],
                            )
                    except httpx.HTTPError as exc:
                        logger.error("Failed to send Telegram message: %s", exc)

                if sent_any:
                    dispatched += 1

        return dispatched

