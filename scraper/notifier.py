"""
Alert Dispatcher (`scraper/notifier.py`) for Westchester Rentals.

Supports rich HTML email dispatches (via smtplib and STARTTLS on port 587)
to Zachary (zachary.zweibel@gmail.com) and Ima (iottoduring@gmail.com),
as well as Discord and Telegram webhooks for `IS_NEW` and `PRICE_DROP` 2BR unit events,
highlighting units inside the April 15 - April 30, 2027 target move-in window.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import logging
import os
import smtplib
import time
from typing import Any, Dict, List, Literal, Optional

from dotenv import load_dotenv
import httpx

from scraper.config import ALERT_RECIPIENTS, TARGET_BUILDINGS, BuildingTarget
from scraper.engines import ScrapedUnitPayload

# Ensure environment variables from .env.local and .env are loaded for CLI runs
load_dotenv(".env.local")
load_dotenv()

logger = logging.getLogger(__name__)

DiffEventType = Literal["IS_NEW", "PRICE_DROP", "TARGET_WINDOW_MATCH"]

WEBHOOK_PACING_DELAY_SECONDS: float = 0.5
EMAIL_PACING_DELAY_SECONDS: float = 0.5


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


class EmailNotifier:
    """
    Dispatches rich, responsive HTML email alert cards to Zachary & Ima via
    standard library `smtplib` and `STARTTLS` on port 587 with a 0.5-second pacing delay.
    """

    def __init__(
        self,
        smtp_host: Optional[str] = None,
        smtp_port: Optional[int] = None,
        smtp_user: Optional[str] = None,
        smtp_pass: Optional[str] = None,
        alert_recipients: Optional[List[str]] = None,
        pacing_delay_seconds: float = EMAIL_PACING_DELAY_SECONDS,
    ) -> None:
        self.smtp_host = (
            smtp_host
            if smtp_host is not None
            else os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
        )
        raw_port = smtp_port if smtp_port is not None else os.environ.get("SMTP_PORT", "587")
        try:
            self.smtp_port = int(raw_port)
        except (ValueError, TypeError):
            self.smtp_port = 587

        self.smtp_user = (
            smtp_user
            if smtp_user is not None
            else os.environ.get("SMTP_USER", "zachary.zweibel@gmail.com").strip()
        )
        # Strictly read from os.environ without any hardcoded plaintext password fallback
        self.smtp_pass = (
            smtp_pass
            if smtp_pass is not None
            else os.environ.get("SMTP_PASS", "").strip()
        )

        if alert_recipients is not None:
            self.alert_recipients = alert_recipients
        elif "ALERT_RECIPIENTS" in os.environ:
            raw_recipients = os.environ.get("ALERT_RECIPIENTS", "")
            self.alert_recipients = [
                r.strip() for r in raw_recipients.split(",") if r.strip()
            ]
        else:
            self.alert_recipients = list(ALERT_RECIPIENTS)

        self.pacing_delay_seconds = pacing_delay_seconds

    @property
    def is_configured(self) -> bool:
        return bool(
            self.smtp_host
            and self.smtp_port
            and self.smtp_user
            and self.smtp_pass
            and self.alert_recipients
        )

    def build_subject(self, event: UnitDiffEvent) -> str:
        """
        Build the email subject line based on target window match, price drop, or new listing.
        """
        building = event.building
        unit = event.unit

        rent_str = (
            f"${unit.rent_monthly:,.0f}" if unit.rent_monthly else "Call for Rent"
        )

        if event.in_target_april_window or "TARGET_WINDOW_MATCH" in event.events:
            return (
                f"🎯 [Target Window Match] {building.name} Unit {unit.unit_number} - "
                f"{unit.layout} ({rent_str})"
            )
        elif "PRICE_DROP" in event.events:
            return (
                f"📉 [Price Drop] {building.name} Unit {unit.unit_number} - {rent_str}"
            )
        else:
            return (
                f"🏠 [New 2BR Unit] {building.name} Unit {unit.unit_number} - {rent_str}"
            )

    def build_plain_text(self, event: UnitDiffEvent) -> str:
        """Construct plain-text fallback representation of the apartment alert."""
        b = event.building
        u = event.unit

        rent_str = f"${u.rent_monthly:,.0f}/mo" if u.rent_monthly else "Call for Rent"
        if "PRICE_DROP" in event.events and event.previous_rent and u.rent_monthly:
            delta = event.previous_rent - u.rent_monthly
            rent_str += f" (was ${event.previous_rent:,.0f}/mo, -${delta:,.0f})"

        net_str = f"${u.net_effective_rent:,.0f}/mo" if u.net_effective_rent else "N/A"
        sqft_str = f"{u.sqft:,} sq ft" if u.sqft else "N/A"
        avail_str = (
            u.available_date.strftime("%B %d, %Y")
            if u.available_date
            else "Available Now / Flexible"
        )

        lines = [
            "=" * 60,
            f"WESTCHESTER 2BR APARTMENT ALERT: {b.name} Unit #{u.unit_number}",
            "=" * 60,
        ]

        if event.in_target_april_window or "TARGET_WINDOW_MATCH" in event.events:
            lines.extend(
                [
                    "🎯 TARGET MOVE-IN WINDOW MATCH: APRIL 15 – 30, 2027",
                    "-" * 60,
                ]
            )

        lines.extend(
            [
                f"Property:         {b.name} ({b.city})",
                f"Address:          {b.address}",
                f"Unit:             #{u.unit_number}",
                f"Layout:           {u.layout}"
                + (f" ({u.floorplan_name})" if u.floorplan_name else ""),
                f"Square Footage:   {sqft_str}",
                f"Monthly Rent:     {rent_str}",
                f"Net Effective:    {net_str}",
                f"Concessions:      {u.concession_notes or 'None listed'}",
                f"Available Date:   {avail_str}",
                f"Pet Policy:       {b.pet_policy}",
                "",
                "TRANSIT & COMMUTE (METRO-NORTH):",
                f"  Station:        {b.station} ({b.line})",
                f"  Walk to Train:  {b.walk_time_minutes} min walk",
                f"  Express to GCT: {b.peak_commute_minutes} min to Grand Central Terminal",
                "",
                f"Apply / View Unit: {u.direct_url}",
                "=" * 60,
            ]
        )
        return "\n".join(lines)

    def build_html(self, event: UnitDiffEvent) -> str:
        """
        Construct a responsive, luxury-styled HTML email card with inline CSS.
        """
        b = event.building
        u = event.unit

        rent_str = f"${u.rent_monthly:,.0f} <span style=\"font-size: 15px; color: #64748b; font-weight: normal;\">/ month</span>" if u.rent_monthly else "Call for Rent"
        price_drop_badge = ""
        if "PRICE_DROP" in event.events and event.previous_rent and u.rent_monthly:
            delta = event.previous_rent - u.rent_monthly
            price_drop_badge = f"""
            <div style="display: inline-block; background-color: #fef2f2; border: 1px solid #fecaca; color: #dc2626; padding: 4px 10px; border-radius: 6px; font-size: 13px; font-weight: 600; margin-top: 6px;">
              📉 Price Drop: was ${event.previous_rent:,.0f}/mo (-${delta:,.0f})
            </div>
            """

        net_str = f"${u.net_effective_rent:,.0f} / mo" if u.net_effective_rent else "N/A"
        sqft_str = f"{u.sqft:,} sq ft" if u.sqft else "N/A"
        avail_str = (
            u.available_date.strftime("%B %d, %Y")
            if u.available_date
            else "Available Now / Flexible"
        )
        concessions_str = u.concession_notes or "None listed"

        is_target_window = (
            event.in_target_april_window or "TARGET_WINDOW_MATCH" in event.events
        )

        target_banner_html = ""
        if is_target_window:
            target_banner_html = """
            <div style="background: linear-gradient(135deg, #059669 0%, #10b981 100%); color: #ffffff; padding: 14px 20px; text-align: center; font-weight: bold; font-size: 14px; letter-spacing: 0.5px; text-transform: uppercase;">
              🎯 Target Move-In Window Match: April 15 – 30, 2027
            </div>
            """

        status_badge_html = ""
        if is_target_window:
            status_badge_html = """
            <span style="background-color: #d1fae5; color: #065f46; font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: 9999px; text-transform: uppercase; letter-spacing: 0.5px; border: 1px solid #a7f3d0;">
              Target Window Match
            </span>
            """
        elif "PRICE_DROP" in event.events:
            status_badge_html = """
            <span style="background-color: #fee2e2; color: #991b1b; font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: 9999px; text-transform: uppercase; letter-spacing: 0.5px; border: 1px solid #fecaca;">
              Price Drop
            </span>
            """
        else:
            status_badge_html = """
            <span style="background-color: #e0e7ff; color: #3730a3; font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: 9999px; text-transform: uppercase; letter-spacing: 0.5px; border: 1px solid #c7d2fe;">
              New 2BR Listing
            </span>
            """

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{b.name} Unit #{u.unit_number}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; -webkit-font-smoothing: antialiased;">
  <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="background-color: #f1f5f9; padding: 24px 12px;">
    <tr>
      <td align="center">
        <!-- Main Card Container -->
        <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="max-width: 620px; background-color: #ffffff; border-radius: 14px; overflow: hidden; border: 1px solid #e2e8f0; box-shadow: 0 4px 12px rgba(15, 23, 42, 0.08);">
          
          {target_banner_html}

          <!-- Header -->
          <tr>
            <td style="padding: 24px 28px 16px 28px; border-bottom: 1px solid #f1f5f9;">
              <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0">
                <tr>
                  <td>
                    {status_badge_html}
                    <h1 style="margin: 12px 0 4px 0; font-size: 24px; font-weight: 800; color: #0f172a; line-height: 1.25;">
                      {b.name} &bull; Unit #{u.unit_number}
                    </h1>
                    <p style="margin: 0; font-size: 14px; color: #64748b;">
                      📍 {b.address} ({b.city}, NY)
                    </p>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Rent & Core Metrics Banner -->
          <tr>
            <td style="padding: 20px 28px; background-color: #f8fafc; border-bottom: 1px solid #f1f5f9;">
              <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0">
                <tr>
                  <td>
                    <div style="font-size: 13px; text-transform: uppercase; letter-spacing: 0.5px; color: #64748b; font-weight: 600;">Monthly Rent</div>
                    <div style="font-size: 28px; font-weight: 800; color: #0f172a; margin-top: 2px;">
                      {rent_str}
                    </div>
                    {price_drop_badge}
                  </td>
                  <td align="right" style="vertical-align: top;">
                    <div style="font-size: 13px; text-transform: uppercase; letter-spacing: 0.5px; color: #64748b; font-weight: 600;">Availability</div>
                    <div style="font-size: 15px; font-weight: 700; color: {'#059669' if is_target_window else '#0f172a'}; margin-top: 4px;">
                      📅 {avail_str}
                    </div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Unit Specs Section -->
          <tr>
            <td style="padding: 24px 28px 16px 28px;">
              <h2 style="margin: 0 0 14px 0; font-size: 15px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; color: #475569;">
                Unit Specifications
              </h2>
              <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="font-size: 14px;">
                <tr>
                  <td width="50%" style="padding-bottom: 10px; color: #64748b;">Layout:</td>
                  <td width="50%" style="padding-bottom: 10px; font-weight: 600; color: #0f172a; text-align: right;">
                    {u.layout}{f" ({u.floorplan_name})" if u.floorplan_name else ""}
                  </td>
                </tr>
                <tr>
                  <td style="padding-bottom: 10px; color: #64748b;">Square Footage:</td>
                  <td style="padding-bottom: 10px; font-weight: 600; color: #0f172a; text-align: right;">{sqft_str}</td>
                </tr>
                <tr>
                  <td style="padding-bottom: 10px; color: #64748b;">Net Effective Rent:</td>
                  <td style="padding-bottom: 10px; font-weight: 600; color: #0f172a; text-align: right;">{net_str}</td>
                </tr>
                <tr>
                  <td style="padding-bottom: 10px; color: #64748b;">Concessions / Specials:</td>
                  <td style="padding-bottom: 10px; font-weight: 600; color: #0f172a; text-align: right;">{concessions_str}</td>
                </tr>
                <tr>
                  <td style="padding-bottom: 10px; color: #64748b;">Pet Policy:</td>
                  <td style="padding-bottom: 10px; font-weight: 600; color: #0f172a; text-align: right;">🐾 {b.pet_policy}</td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Transit & Metro-North Commute -->
          <tr>
            <td style="padding: 0 28px 24px 28px;">
              <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px 20px;">
                <h3 style="margin: 0 0 10px 0; font-size: 14px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; color: #1e293b;">
                  🚆 Metro-North Commute to Grand Central
                </h3>
                <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="font-size: 14px;">
                  <tr>
                    <td style="color: #64748b; padding-bottom: 6px;">Station & Line:</td>
                    <td style="font-weight: 600; color: #0f172a; text-align: right; padding-bottom: 6px;">
                      {b.station} ({b.line})
                    </td>
                  </tr>
                  <tr>
                    <td style="color: #64748b; padding-bottom: 6px;">Station Walk Time:</td>
                    <td style="font-weight: 600; color: #0f172a; text-align: right; padding-bottom: 6px;">
                      🚶 {b.walk_time_minutes} min walk
                    </td>
                  </tr>
                  <tr>
                    <td style="color: #64748b;">Peak Express to GCT:</td>
                    <td style="font-weight: 700; color: #0f172a; text-align: right;">
                      ⏱️ {b.peak_commute_minutes} min travel time
                    </td>
                  </tr>
                </table>
              </div>
            </td>
          </tr>

          <!-- CTA Button -->
          <tr>
            <td align="center" style="padding: 0 28px 32px 28px;">
              <table role="presentation" border="0" cellspacing="0" cellpadding="0" style="margin: 0 auto;">
                <tr>
                  <td align="center" style="border-radius: 8px; background-color: #0f172a;">
                    <a href="{u.direct_url}" target="_blank" style="display: inline-block; padding: 14px 32px; font-size: 15px; font-weight: 700; color: #ffffff; text-decoration: none; border-radius: 8px; letter-spacing: 0.3px;">
                      View Floor Plan &amp; Apply Directly &rarr;
                    </a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="background-color: #f8fafc; border-top: 1px solid #f1f5f9; padding: 16px 28px; text-align: center; font-size: 12px; color: #94a3b8;">
              Westchester Luxury Rentals Tracker &bull; Dual-Reviewer Alert for Zachary &amp; Ima
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
        return html

    def build_digest_subject(self, events: List[UnitDiffEvent]) -> str:
        """Build subject line for consolidated digest email."""
        actionable = [ev for ev in events if ev.should_notify]
        target_matches = [
            ev for ev in actionable if ev.in_target_april_window or "TARGET_WINDOW_MATCH" in ev.events
        ]
        price_drops = [ev for ev in actionable if "PRICE_DROP" in ev.events]

        if target_matches:
            return (
                f"🎯 [Target Window Match] Westchester Rentals Digest: "
                f"{len(target_matches)} April 2027 Unit(s) Found ({len(actionable)} Total)"
            )
        elif price_drops:
            return (
                f"📉 [Price Drop Alert] Westchester Rentals Digest: "
                f"{len(price_drops)} Price Drop(s) Detected ({len(actionable)} Total 2BRs)"
            )
        else:
            return (
                f"🏠 [Inventory Update] Westchester Rentals Digest: "
                f"{len(actionable)} Active 2BR Units Available"
            )

    def build_digest_plain_text(self, events: List[UnitDiffEvent]) -> str:
        """Construct plain-text fallback representation of the consolidated digest."""
        actionable = [ev for ev in events if ev.should_notify]
        target_matches = [
            ev for ev in actionable if ev.in_target_april_window or "TARGET_WINDOW_MATCH" in ev.events
        ]
        price_drops = [ev for ev in actionable if "PRICE_DROP" in ev.events]

        lines = [
            "=" * 70,
            "WESTCHESTER LUXURY RENTALS — 2BR INVENTORY DIGEST",
            "=" * 70,
            f"Total Units:          {len(actionable)}",
            f"April 2027 Matches:   {len(target_matches)}",
            f"Price Drops:          {len(price_drops)}",
            "-" * 70,
        ]

        if target_matches:
            lines.append("🎯 TARGET MOVE-IN WINDOW MATCHES (APRIL 15 – 30, 2027):")
            for ev in target_matches:
                b, u = ev.building, ev.unit
                rent = f"${u.rent_monthly:,.0f}/mo" if u.rent_monthly else "Call for Rent"
                lines.append(
                    f"  * {b.name} Unit #{u.unit_number} ({u.layout}) - {rent} | "
                    f"Avail: {u.available_date} | {u.direct_url}"
                )
            lines.append("-" * 70)

        lines.append("ALL 2BR UNITS IN CURRENT RUN:")
        for ev in actionable:
            b, u = ev.building, ev.unit
            rent = f"${u.rent_monthly:,.0f}/mo" if u.rent_monthly else "Call for Rent"
            if "PRICE_DROP" in ev.events and ev.previous_rent and u.rent_monthly:
                delta = ev.previous_rent - u.rent_monthly
                rent += f" [PRICE DROP: was ${ev.previous_rent:,.0f}/mo (-${delta:,.0f})]"

            sqft_str = f"{u.sqft:,} sq ft" if u.sqft else "N/A"
            avail_str = str(u.available_date) if u.available_date else "Available Now"
            transit = f"{b.walk_time_minutes}m walk to {b.station} ({b.line}) -> {b.peak_commute_minutes}m GCT"

            lines.append(
                f"\n[{b.name} - #{u.unit_number}] {u.layout} ({u.floorplan_name or '2BR'})\n"
                f"  Rent:        {rent}\n"
                f"  SqFt:        {sqft_str}\n"
                f"  Available:   {avail_str}\n"
                f"  Transit:     {transit}\n"
                f"  Link:        {u.direct_url}"
            )

        lines.extend(["\n" + "=" * 70, "Target criteria: 2BR | April 15-30, 2027 | 2 Cats Allowed | Metro-North Transit"])
        return "\n".join(lines)

    def build_digest_html(self, events: List[UnitDiffEvent]) -> str:
        """Construct a responsive, luxury-styled HTML email digest containing all unit events."""
        actionable = [ev for ev in events if ev.should_notify]
        target_matches = [
            ev for ev in actionable if ev.in_target_april_window or "TARGET_WINDOW_MATCH" in ev.events
        ]
        price_drops = [ev for ev in actionable if "PRICE_DROP" in ev.events]

        # Top target banner
        target_banner_html = ""
        if target_matches:
            target_banner_html = f"""
            <div style="background: linear-gradient(135deg, #059669 0%, #10b981 100%); color: #ffffff; padding: 14px 20px; text-align: center; font-weight: bold; font-size: 14px; letter-spacing: 0.5px; text-transform: uppercase;">
              🎯 {len(target_matches)} Target Move-In Window Match(es): April 15 – 30, 2027
            </div>
            """

        # Generate cards for each unit
        cards_html_list: List[str] = []
        for ev in actionable:
            b = ev.building
            u = ev.unit
            is_target = ev.in_target_april_window or "TARGET_WINDOW_MATCH" in ev.events
            is_drop = "PRICE_DROP" in ev.events

            rent_str = f"${u.rent_monthly:,.0f} <span style=\"font-size: 13px; color: #64748b; font-weight: normal;\">/ mo</span>" if u.rent_monthly else "Call for Rent"
            
            price_drop_badge = ""
            if is_drop and ev.previous_rent and u.rent_monthly:
                delta = ev.previous_rent - u.rent_monthly
                price_drop_badge = f"""
                <span style="background-color: #fef2f2; border: 1px solid #fecaca; color: #dc2626; padding: 3px 8px; border-radius: 6px; font-size: 12px; font-weight: 600; margin-left: 6px;">
                  📉 -${delta:,.0f}
                </span>
                """

            badge_html = ""
            border_color = "#e2e8f0"
            if is_target:
                border_color = "#10b981"
                badge_html = """
                <span style="background-color: #d1fae5; color: #065f46; font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 9999px; text-transform: uppercase; border: 1px solid #a7f3d0;">
                  🎯 Target Window
                </span>
                """
            elif is_drop:
                border_color = "#ef4444"
                badge_html = """
                <span style="background-color: #fee2e2; color: #991b1b; font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 9999px; text-transform: uppercase; border: 1px solid #fecaca;">
                  📉 Price Drop
                </span>
                """
            else:
                badge_html = """
                <span style="background-color: #e0e7ff; color: #3730a3; font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 9999px; text-transform: uppercase; border: 1px solid #c7d2fe;">
                  🏠 Active 2BR
                </span>
                """

            sqft_str = f"{u.sqft:,} sq ft" if u.sqft else "N/A"
            avail_str = u.available_date.strftime("%b %d, %Y") if u.available_date else "Available Now"
            transit_str = f"{b.walk_time_minutes}m walk to {b.station} ({b.line}) &bull; {b.peak_commute_minutes}m GCT"

            card_html = f"""
            <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="background-color: #ffffff; border-radius: 10px; border: 1px solid {border_color}; margin-bottom: 14px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.05);">
              <tr>
                <td style="padding: 16px 20px;">
                  <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0">
                    <tr>
                      <td valign="top">
                        <div style="margin-bottom: 6px;">
                          {badge_html}
                          <span style="font-size: 12px; color: #64748b; font-weight: 600; margin-left: 6px;">{b.city}, NY</span>
                        </div>
                        <h2 style="margin: 0 0 2px 0; font-size: 18px; font-weight: 700; color: #0f172a;">
                          {b.name} &bull; Unit #{u.unit_number}
                        </h2>
                        <div style="font-size: 13px; color: #475569; margin-bottom: 8px;">
                          {u.layout} {f"&bull; {u.floorplan_name}" if u.floorplan_name else ""} &bull; {sqft_str}
                        </div>
                        <div style="font-size: 12px; color: #64748b;">
                          🚆 {transit_str}
                        </div>
                      </td>
                      <td align="right" valign="top" style="white-space: nowrap; padding-left: 14px;">
                        <div style="font-size: 20px; font-weight: 800; color: #0f172a;">
                          {rent_str} {price_drop_badge}
                        </div>
                        <div style="font-size: 12px; color: #059669; font-weight: 600; margin-top: 4px;">
                          📅 {avail_str}
                        </div>
                        <div style="margin-top: 10px;">
                          <a href="{u.direct_url}" target="_blank" style="display: inline-block; background-color: #0f172a; color: #ffffff; text-decoration: none; font-size: 12px; font-weight: 600; padding: 6px 14px; border-radius: 6px;">
                            View Listing &rarr;
                          </a>
                        </div>
                      </td>
                    </tr>
                  </table>
                </td>
              </tr>
            </table>
            """
            cards_html_list.append(card_html)

        all_cards_rendered = "\n".join(cards_html_list)

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Westchester Rentals 2BR Inventory Digest</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; -webkit-font-smoothing: antialiased;">
  <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="background-color: #f1f5f9; padding: 24px 12px;">
    <tr>
      <td align="center">
        <!-- Main Card Container -->
        <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="max-width: 660px; background-color: #ffffff; border-radius: 14px; overflow: hidden; border: 1px solid #e2e8f0; box-shadow: 0 4px 14px rgba(15, 23, 42, 0.08);">
          
          {target_banner_html}

          <!-- Header -->
          <tr>
            <td style="padding: 24px 28px 16px 28px; background-color: #0f172a; color: #ffffff;">
              <h1 style="margin: 0 0 6px 0; font-size: 22px; font-weight: 800; color: #ffffff; letter-spacing: -0.3px;">
                Westchester Luxury Rentals &bull; 2BR Digest
              </h1>
              <p style="margin: 0; font-size: 13px; color: #94a3b8;">
                Automated inventory scan for Zachary &amp; Ima &bull; April 2027 Move-In Tracker
              </p>
            </td>
          </tr>

          <!-- Metrics Bar -->
          <tr>
            <td style="padding: 14px 28px; background-color: #f8fafc; border-bottom: 1px solid #e2e8f0;">
              <table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0">
                <tr>
                  <td align="center" style="border-right: 1px solid #e2e8f0; padding: 0 8px;">
                    <div style="font-size: 20px; font-weight: 800; color: #0f172a;">{len(actionable)}</div>
                    <div style="font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: 600;">Active 2BRs</div>
                  </td>
                  <td align="center" style="border-right: 1px solid #e2e8f0; padding: 0 8px;">
                    <div style="font-size: 20px; font-weight: 800; color: #059669;">{len(target_matches)}</div>
                    <div style="font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: 600;">April Matches</div>
                  </td>
                  <td align="center" style="padding: 0 8px;">
                    <div style="font-size: 20px; font-weight: 800; color: #dc2626;">{len(price_drops)}</div>
                    <div style="font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: 600;">Price Drops</div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Listings Body -->
          <tr>
            <td style="padding: 20px 24px; background-color: #f8fafc;">
              {all_cards_rendered}
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="padding: 16px 28px; background-color: #ffffff; border-top: 1px solid #e2e8f0; font-size: 12px; color: #64748b; text-align: center;">
              Criteria: 2 Bedrooms &bull; Target Move-In: April 15 – 30, 2027 &bull; 2 Cats Allowed &bull; Metro-North Proximity
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""
        return html

    def build_digest_mime_message(
        self,
        events: List[UnitDiffEvent],
        recipient: str,
    ) -> MIMEMultipart:
        """Construct the MIME multipart/alternative digest message for a recipient."""
        msg = MIMEMultipart("alternative")
        msg["Subject"] = self.build_digest_subject(events)
        msg["From"] = f"Westchester Rentals Tracker <{self.smtp_user}>"
        msg["To"] = recipient

        part_plain = MIMEText(self.build_digest_plain_text(events), "plain", "utf-8")
        part_html = MIMEText(self.build_digest_html(events), "html", "utf-8")

        msg.attach(part_plain)
        msg.attach(part_html)
        return msg

    def send_digest_email_sync(
        self,
        events: List[UnitDiffEvent],
        recipient: str,
    ) -> bool:
        """
        Synchronously connect via SMTP + STARTTLS on port 587 and dispatch the consolidated digest.
        """
        if not self.is_configured:
            logger.warning(
                "Cannot send digest email to %s: SMTP credentials are not fully configured "
                "(host=%s, user=%s, pass_set=%s).",
                recipient,
                self.smtp_host,
                self.smtp_user,
                bool(self.smtp_pass),
            )
            return False

        msg = self.build_digest_mime_message(events, recipient)
        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(self.smtp_user, self.smtp_pass)
                server.send_message(msg, from_addr=self.smtp_user, to_addrs=[recipient])
            logger.info("Successfully dispatched consolidated digest email to %s", recipient)
            return True
        except Exception as exc:
            logger.error("Failed to send digest email to %s via SMTP: %s", recipient, exc)
            return False

    def build_mime_message(
        self,
        event: UnitDiffEvent,
        recipient: str,
    ) -> MIMEMultipart:
        """Construct the MIME multipart/alternative email message for a recipient."""
        msg = MIMEMultipart("alternative")
        msg["Subject"] = self.build_subject(event)
        msg["From"] = f"Westchester Rentals Tracker <{self.smtp_user}>"
        msg["To"] = recipient

        part_plain = MIMEText(self.build_plain_text(event), "plain", "utf-8")
        part_html = MIMEText(self.build_html(event), "html", "utf-8")

        msg.attach(part_plain)
        msg.attach(part_html)
        return msg

    def send_single_email_sync(
        self,
        event: UnitDiffEvent,
        recipient: str,
    ) -> bool:
        """
        Synchronously connect via SMTP + STARTTLS on port 587 and dispatch a single message.
        """
        if not self.is_configured:
            logger.warning(
                "Cannot send email to %s: SMTP credentials are not fully configured "
                "(host=%s, user=%s, pass_set=%s).",
                recipient,
                self.smtp_host,
                self.smtp_user,
                bool(self.smtp_pass),
            )
            return False

        msg = self.build_mime_message(event, recipient)
        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(self.smtp_user, self.smtp_pass)
                server.send_message(msg, from_addr=self.smtp_user, to_addrs=[recipient])
            logger.info("Successfully dispatched email alert to %s", recipient)
            return True
        except Exception as exc:
            logger.error("Failed to send email to %s via SMTP: %s", recipient, exc)
            return False

    async def dispatch_event(
        self,
        event: UnitDiffEvent,
        dry_run: bool = False,
    ) -> int:
        """
        Dispatch a single UnitDiffEvent to all configured ALERT_RECIPIENTS with
        a 0.5-second pacing delay between messages.
        """
        if not event.should_notify:
            return 0

        recipients = self.alert_recipients
        if not recipients:
            logger.warning("No ALERT_RECIPIENTS configured; skipping email dispatch.")
            return 0

        if dry_run:
            subject = self.build_subject(event)
            logger.info(
                "[DRY-RUN] Would send email alert %r to %d recipient(s): %s",
                subject,
                len(recipients),
                ", ".join(recipients),
            )
            return len(recipients)

        if not self.is_configured:
            logger.warning(
                "SMTP credentials not fully configured; skipping email alert for %s Unit %s",
                event.building.name,
                event.unit.unit_number,
            )
            return 0

        sent_count = 0
        for idx, recipient in enumerate(recipients):
            if idx > 0 and self.pacing_delay_seconds > 0:
                await asyncio.sleep(self.pacing_delay_seconds)

            success = await asyncio.to_thread(
                self.send_single_email_sync, event, recipient
            )
            if success:
                sent_count += 1

        return sent_count

    async def dispatch_events(
        self,
        events: List[UnitDiffEvent],
        dry_run: bool = False,
    ) -> int:
        """
        Consolidate actionable unit diff events into a single digest email per recipient
        with 0.5-second pacing between recipients.
        """
        actionable = [ev for ev in events if ev.should_notify]
        if not actionable:
            return 0

        recipients = self.alert_recipients
        if not recipients:
            logger.warning("No ALERT_RECIPIENTS configured; skipping email digest dispatch.")
            return 0

        if dry_run:
            logger.info(
                "[DRY-RUN] Would dispatch 1 consolidated digest email (%d unit event(s)) to %d recipient(s): %s",
                len(actionable),
                len(recipients),
                ", ".join(recipients),
            )
            return len(recipients)

        if not self.is_configured:
            logger.warning(
                "SMTP credentials not fully configured; skipping email digest for %d unit event(s).",
                len(actionable),
            )
            return 0

        total_dispatched = 0
        for idx, recipient in enumerate(recipients):
            if idx > 0 and self.pacing_delay_seconds > 0:
                await asyncio.sleep(self.pacing_delay_seconds)

            success = await asyncio.to_thread(
                self.send_digest_email_sync, actionable, recipient
            )
            if success:
                total_dispatched += 1

        return total_dispatched

    def send_feedback_email_sync(
        self,
        category: str,
        message: str,
        sender_name: str = "Ima",
        sender_email: str = "iottoduring@gmail.com",
        recipient_email: str = "zachary.zweibel@gmail.com",
        page_url: str = "",
        created_at: str = "",
    ) -> bool:
        """Send an HTML + plaintext feedback email from Ima to Zach via SMTP STARTTLS."""
        if not self.is_configured:
            logger.info("SMTP not configured; skipping feedback email dispatch.")
            return False

        import html as _html

        subject = f"[Westchester Rentals] {sender_name}'s Feedback: {category}"
        plain_body = (
            f"From: {sender_name} ({sender_email})\n"
            f"Category: {category}\n"
            f"Submitted: {created_at or 'N/A'}\n"
            + (f"Page: {page_url}\n" if page_url else "")
            + f"\n{message}\n"
        )
        safe_category = _html.escape(category)
        safe_sender = _html.escape(f"{sender_name} ({sender_email})")
        safe_msg = _html.escape(message).replace("\n", "<br>")
        safe_url = _html.escape(page_url)
        safe_time = _html.escape(created_at or "")

        html_body = f"""<!doctype html>
<html>
<body style="margin:0;padding:24px;background:#0f172a;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#e2e8f0;">
  <div style="max-width:560px;margin:0 auto;background:#1e293b;border:1px solid #334155;border-radius:14px;overflow:hidden;">
    <div style="padding:18px 22px;background:linear-gradient(135deg,#be123c,#e11d48);color:#ffffff;">
      <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.08em;opacity:0.9;">Westchester Rentals Dashboard</div>
      <div style="font-size:20px;font-weight:700;margin-top:4px;">{ _html.escape(sender_name) }'s Feedback — {safe_category}</div>
    </div>
    <div style="padding:22px;font-size:14px;line-height:1.6;">
      <p style="margin:0 0 12px;color:#94a3b8;font-size:12px;">
        <strong style="color:#e2e8f0;">From:</strong> {safe_sender}<br>
        {f'<strong style="color:#e2e8f0;">Submitted:</strong> {safe_time}<br>' if safe_time else ''}
        {f'<strong style="color:#e2e8f0;">Page:</strong> <a href="{safe_url}" style="color:#38bdf8;">{safe_url}</a>' if safe_url else ''}
      </p>
      <div style="padding:14px 16px;background:#0f172a;border:1px solid #334155;border-radius:10px;color:#f8fafc;">
        {safe_msg}
      </div>
    </div>
  </div>
</body>
</html>"""

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.smtp_user
        msg["To"] = recipient_email
        msg["Reply-To"] = sender_email
        msg.attach(MIMEText(plain_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(self.smtp_user, self.smtp_pass)
                server.sendmail(self.smtp_user, [recipient_email], msg.as_string())
            logger.info("Successfully dispatched feedback email to %s", recipient_email)
            return True
        except Exception as exc:
            logger.error("Failed to dispatch feedback email: %s", exc)
            return False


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


def send_test_email(to_email: Optional[str] = None) -> bool:
    """
    Standalone helper function that dispatches a sample 2BR target-match card
    for 360 Huguenot to test SMTP authentication and responsive HTML layout.

    Usage:
        python -c "from scraper.notifier import send_test_email; send_test_email()"
    """
    building = TARGET_BUILDINGS.get("360-huguenot")
    if building is None:
        raise ValueError("360-huguenot building configuration not found.")

    sample_unit = ScrapedUnitPayload(
        unit_number="1402",
        layout="2BR / 2BA",
        bedrooms=2,
        bathrooms=2.0,
        sqft=1125,
        rent_monthly=4250.0,
        gross_rent=4250.0,
        net_effective_rent=3923.0,
        concession_notes="1 Month Free on a 13-Month Lease (April 2027 Move-In Special)",
        available_date=date(2027, 4, 18),
        floorplan_name="B2 - Sound View",
        direct_url="https://www.360huguenot.com/floorplans/b2-unit-1402",
        is_active=True,
    )

    sample_event = UnitDiffEvent(
        building=building,
        unit=sample_unit,
        events=["IS_NEW", "TARGET_WINDOW_MATCH"],
        previous_rent=None,
        in_target_april_window=True,
    )

    notifier = EmailNotifier()
    recipients = [to_email] if to_email else notifier.alert_recipients

    if not recipients:
        logger.error("No recipient specified and ALERT_RECIPIENTS is empty.")
        return False

    logger.info(
        "Dispatching test HTML email for %s Unit %s to %s via %s:%s",
        building.name,
        sample_unit.unit_number,
        recipients,
        notifier.smtp_host,
        notifier.smtp_port,
    )

    success_all = True
    for idx, recipient in enumerate(recipients):
        if idx > 0:
            time.sleep(notifier.pacing_delay_seconds)
        success = notifier.send_single_email_sync(sample_event, recipient)
        if not success:
            success_all = False

    return success_all
