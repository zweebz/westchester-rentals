"""
Orchestration & Diff-Detection Runner (`scraper/runner.py`) for Westchester Rentals.

Usage:
    python -m scraper.runner
    python -m scraper.runner --dry-run
    python -m scraper.runner --building stella-new-rochelle --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import logging
import sys
from typing import Any, Dict, List, Optional, Set

from dotenv import load_dotenv

# Ensure environment variables from .env.local and .env are loaded for CLI runs
load_dotenv(".env.local")
load_dotenv()

from scraper.config import BuildingTarget, SEARCH_CRITERIA, TARGET_BUILDINGS
from scraper.engines import (
    BaseScraperEngine,
    ScrapedUnitPayload,
    clear_sightmap_cache,
    get_engine_for_building,
    get_firestore_client,
)
try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except ImportError:
    FieldFilter = None
from scraper.notifier import (
    DiffEventType,
    EmailNotifier,
    UnitDiffEvent,
    WebhookNotifier,
)

logger = logging.getLogger("scraper.runner")


def evaluate_unit_diff(
    engine: BaseScraperEngine,
    unit: ScrapedUnitPayload,
    existing_doc_data: Optional[Dict[str, Any]],
) -> UnitDiffEvent:
    """
    Compare a newly scraped 2BR unit against its current Firestore document snapshot
    and return a `UnitDiffEvent` detailing `IS_NEW`, `PRICE_DROP`, and
    `TARGET_WINDOW_MATCH` state transitions.
    """
    events: List[DiffEventType] = []
    previous_rent: Optional[float] = None

    in_target_window = engine.is_in_target_move_in_window(unit.available_date)

    if existing_doc_data is None or not existing_doc_data.get("is_active", True):
        events.append("IS_NEW")
    else:
        raw_prev_rent = existing_doc_data.get("rent_monthly")
        if raw_prev_rent is not None:
            try:
                previous_rent = float(raw_prev_rent)
            except (ValueError, TypeError):
                previous_rent = None

        if (
            previous_rent is not None
            and unit.rent_monthly is not None
            and unit.rent_monthly < previous_rent
        ):
            events.append("PRICE_DROP")

    if in_target_window:
        events.append("TARGET_WINDOW_MATCH")

    return UnitDiffEvent(
        building=engine.building,
        unit=unit,
        events=events,
        previous_rent=previous_rent,
        in_target_april_window=in_target_window,
    )


def ingest_building_units_to_firestore(
    db: Any,
    engine: BaseScraperEngine,
    scraped_units: List[ScrapedUnitPayload],
) -> List[UnitDiffEvent]:
    """
    Synchronize scraped 2BR units for a single building with Firestore (`units` collection):
    1. Fetches `units/{building_slug}_{unit_number}` for each scraped unit.
    2. Detects `IS_NEW`, `PRICE_DROP`, and `TARGET_WINDOW_MATCH` events.
    3. Upserts the unit with `merge=True`, updating pricing, availability, `is_active=True`,
       and `last_seen_at=now()`, while strictly omitting `evaluations` so Zach and Ima's
       saved reviews are never overwritten.
    4. Safety Guard: Only marks previously active units `is_active=False` if the scraper
       successfully parsed at least 1 unit (`len(scraped_units) >= 1`) in the current run.
    """
    building = engine.building
    units_col = db.collection("units")
    diff_events: List[UnitDiffEvent] = []
    active_doc_ids: Set[str] = set()
    now_iso = datetime.now(timezone.utc).isoformat()

    for unit in scraped_units:
        doc_id = f"{building.slug}_{unit.unit_number}"
        active_doc_ids.add(doc_id)

        doc_ref = units_col.document(doc_id)
        snapshot = doc_ref.get()
        existing_data: Optional[Dict[str, Any]] = (
            snapshot.to_dict() if snapshot.exists else None
        )

        diff_event = evaluate_unit_diff(engine, unit, existing_data)
        diff_events.append(diff_event)

        payload = engine.build_firestore_unit_payload(unit)
        payload["is_active"] = True
        payload["last_seen_at"] = now_iso
        # Strictly guarantee `evaluations` is never included in the upsert payload
        payload.pop("evaluations", None)

        doc_ref.set(payload, merge=True)

    # Safety Guard: Only deactivate missing units if the scraper parsed >= 1 unit
    # for this building in the current run, preventing transient portal outages from
    # wiping active listings.
    if len(scraped_units) >= 1:
        if FieldFilter is not None:
            existing_query = units_col.where(
                filter=FieldFilter("building_slug", "==", building.slug)
            ).stream()
        else:
            existing_query = units_col.where("building_slug", "==", building.slug).stream()
        deactivated_count = 0
        for existing_doc in existing_query:
            if existing_doc.id not in active_doc_ids:
                existing_dict = existing_doc.to_dict() or {}
                if existing_dict.get("is_active", False):
                    units_col.document(existing_doc.id).set(
                        {
                            "is_active": False,
                            "last_seen_at": now_iso,
                        },
                        merge=True,
                    )
                    deactivated_count += 1

        if deactivated_count > 0:
            logger.info(
                "Marked %d delisted unit(s) is_active=False for %s",
                deactivated_count,
                building.name,
            )
    else:
        logger.warning(
            "Safety guard triggered for %s: 0 units parsed in current run; "
            "preserving existing active units in Firestore.",
            building.name,
        )

    return diff_events


async def run_all_scrapers(
    dry_run: bool = False,
    building_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Orchestrate scraping, diff-detection, Firestore persistence, and webhook
    notifications across all configured Westchester luxury properties.
    """
    clear_sightmap_cache()

    targets: List[BuildingTarget] = [
        b
        for slug, b in TARGET_BUILDINGS.items()
        if building_filter is None or slug == building_filter
    ]

    if not targets:
        raise ValueError(
            f"No target building matched slug={building_filter!r}. "
            f"Available slugs: {', '.join(TARGET_BUILDINGS.keys())}"
        )

    db: Any = None
    if not dry_run:
        db = get_firestore_client()

    all_scraped_units: List[tuple[BuildingTarget, ScrapedUnitPayload]] = []
    all_diff_events: List[UnitDiffEvent] = []
    building_errors: Dict[str, str] = {}

    for building in targets:
        try:
            engine = get_engine_for_building(building, criteria=SEARCH_CRITERIA)
            scraped_units = await engine.scrape()

            for unit in scraped_units:
                all_scraped_units.append((building, unit))

            if dry_run:
                for unit in scraped_units:
                    all_diff_events.append(evaluate_unit_diff(engine, unit, None))
            else:
                building_events = ingest_building_units_to_firestore(
                    db=db,
                    engine=engine,
                    scraped_units=scraped_units,
                )
                all_diff_events.extend(building_events)

        except Exception as exc:
            logger.exception(
                "Isolated error while scraping %s (%s): %s",
                building.name,
                building.scraper_engine,
                exc,
            )
            building_errors[building.slug] = str(exc)

    webhook_notifier = WebhookNotifier()
    dispatched_webhooks = await webhook_notifier.dispatch_events(
        all_diff_events, dry_run=dry_run
    )

    email_notifier = EmailNotifier()
    dispatched_emails = await email_notifier.dispatch_events(
        all_diff_events, dry_run=dry_run
    )

    _print_run_summary(
        all_scraped_units=all_scraped_units,
        all_diff_events=all_diff_events,
        building_errors=building_errors,
        dry_run=dry_run,
        webhook_alerts=dispatched_webhooks,
        email_alerts=dispatched_emails,
    )

    return {
        "buildings_targeted": len(targets),
        "buildings_succeeded": len(targets) - len(building_errors),
        "buildings_failed": len(building_errors),
        "total_2br_units": len(all_scraped_units),
        "diff_events": len(all_diff_events),
        "alerts_dispatched": dispatched_webhooks,
        "email_alerts_dispatched": dispatched_emails,
        "errors": building_errors,
    }


def _print_run_summary(
    all_scraped_units: List[tuple[BuildingTarget, ScrapedUnitPayload]],
    all_diff_events: List[UnitDiffEvent],
    building_errors: Dict[str, str],
    dry_run: bool,
    webhook_alerts: int = 0,
    email_alerts: int = 0,
) -> None:
    """Log a formatted table of scraped 2BR units and detected diff events."""
    mode_label = "DRY-RUN" if dry_run else "PRODUCTION"
    print(f"\n=== Westchester Rentals Scraper Summary [{mode_label}] ===")
    print(
        f"{'Building':<22} | {'Engine':<9} | {'Unit':<6} | {'Layout':<9} | "
        f"{'SqFt':<6} | {'Rent/Mo':<10} | {'Net Rent':<10} | {'Available':<12} | {'Events'}"
    )
    print("-" * 116)

    event_map: Dict[str, UnitDiffEvent] = {
        f"{ev.building.slug}_{ev.unit.unit_number}": ev for ev in all_diff_events
    }

    for building, unit in all_scraped_units:
        key = f"{building.slug}_{unit.unit_number}"
        ev = event_map.get(key)
        ev_str = ", ".join(ev.events) if ev and ev.events else "-"
        sqft_str = str(unit.sqft) if unit.sqft else "N/A"
        rent_str = f"${unit.rent_monthly:,.0f}" if unit.rent_monthly else "N/A"
        net_str = (
            f"${unit.net_effective_rent:,.0f}" if unit.net_effective_rent else "N/A"
        )
        avail_str = (
            unit.available_date.isoformat() if unit.available_date else "Immediate"
        )
        print(
            f"{building.name[:22]:<22} | {building.scraper_engine:<9} | "
            f"{unit.unit_number:<6} | {unit.layout:<9} | {sqft_str:<6} | "
            f"{rent_str:<10} | {net_str:<10} | {avail_str:<12} | {ev_str}"
        )

    print("-" * 116)
    target_matches = sum(1 for ev in all_diff_events if ev.in_target_april_window)
    print(
        f"Total 2BR Units: {len(all_scraped_units)} | "
        f"April 15-30, 2027 Target Window Matches: {target_matches} | "
        f"Webhook Alerts: {webhook_alerts} | "
        f"Email Alerts: {email_alerts} | "
        f"Building Errors: {len(building_errors)}\n"
    )


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Westchester Rentals 2BR Scraper & Firestore Diff Runner"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run scrapers and diff simulation without writing to Firestore or posting live webhooks.",
    )
    parser.add_argument(
        "--building",
        type=str,
        default=None,
        help="Optional building slug to run a single target property (e.g. 'stella-new-rochelle').",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    load_dotenv(".env.local")
    load_dotenv()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    args = parse_args(argv)
    summary = asyncio.run(
        run_all_scrapers(dry_run=args.dry_run, building_filter=args.building)
    )
    if summary["total_2br_units"] == 0:
        logger.error("No 2BR units were parsed across target buildings.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

