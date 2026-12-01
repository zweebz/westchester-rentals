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
from datetime import date, datetime, timezone
import logging
import re
import sys
from typing import Any, Dict, List, Optional, Set

from dotenv import load_dotenv

# Ensure environment variables from .env.local and .env are loaded for CLI runs
load_dotenv(".env.local")
load_dotenv()

from scraper.config import (
    NEW_ROCHELLE_TARGET_SLUGS,
    BuildingTarget,
    SEARCH_CRITERIA,
    TARGET_BUILDINGS,
)
from scraper.engines import (
    BaseScraperEngine,
    PriceHistoryEntry,
    ScrapedUnitPayload,
    clear_sightmap_cache,
    get_engine_for_building,
    get_firestore_client,
    is_valid_rent,
    sanitize_unit_number,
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
from scraper.places import (
    GooglePlaceReview,
    GooglePlacesClient,
    enrich_building_google_reviews,
)
from scraper.routes import (
    BuildingCommute,
    GoogleRoutesClient,
    enrich_building_routes,
)
from scraper.geo import (
    BuildingGeo,
    GoogleGeoClient,
    enrich_building_geo,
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


_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _extract_iso_date_prefix(raw_timestamp: Any) -> Optional[str]:
    if isinstance(raw_timestamp, str) and len(raw_timestamp) >= 10:
        prefix = raw_timestamp[:10]
        if _ISO_DATE_RE.match(prefix):
            return prefix
    return None


def _to_optional_float(raw_value: Any) -> Optional[float]:
    if raw_value is None or isinstance(raw_value, bool):
        return None
    if isinstance(raw_value, (int, float)):
        return float(raw_value)
    return None


def build_updated_price_history(
    existing_doc_data: Optional[Dict[str, Any]],
    unit: ScrapedUnitPayload,
    today_iso: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Append or deduplicate a unit's historical price & availability snapshot.

    - Preserves valid prior entries without mutating `existing_doc_data`.
    - Backfills a prior snapshot for legacy Firestore documents that lack
      `price_history` when rent, net rent, or availability has changed.
    - Deduplicates unchanged consecutive runs and overwrites same-day changes
      so there is at most one snapshot per calendar date.
    """
    today_str = today_iso or datetime.now(timezone.utc).date().isoformat()

    history: List[Dict[str, Any]] = []
    raw_history = (existing_doc_data or {}).get("price_history")
    if isinstance(raw_history, list):
        for item in raw_history:
            if not isinstance(item, dict):
                continue
            item_date = item.get("date")
            item_rent = _to_optional_float(item.get("rent_monthly"))
            if not isinstance(item_date, str) or item_rent is None:
                continue
            item_net = _to_optional_float(item.get("net_effective_rent"))
            raw_avail = item.get("available_date")
            item_avail = (
                raw_avail.strip()
                if isinstance(raw_avail, str) and raw_avail.strip()
                else None
            )
            history.append(
                PriceHistoryEntry(
                    date=item_date,
                    rent_monthly=item_rent,
                    net_effective_rent=item_net,
                    available_date=item_avail,
                ).model_dump()
            )

    current_rent = _to_optional_float(unit.rent_monthly)
    if current_rent is None:
        return history

    current_net = _to_optional_float(unit.net_effective_rent)
    if current_net is None:
        current_net = current_rent

    if isinstance(unit.available_date, date):
        current_avail: Optional[str] = unit.available_date.isoformat()
    elif isinstance(unit.available_date, str) and unit.available_date.strip():
        current_avail = unit.available_date.strip()
    else:
        current_avail = None

    # Legacy backfill if existing Firestore doc had no `price_history` yet
    if not history and existing_doc_data:
        prev_rent = _to_optional_float(existing_doc_data.get("rent_monthly"))
        if prev_rent is not None:
            prev_net = _to_optional_float(existing_doc_data.get("net_effective_rent"))
            if prev_net is None:
                prev_net = prev_rent
            raw_prev_avail = existing_doc_data.get("available_date")
            prev_avail = (
                raw_prev_avail.strip()
                if isinstance(raw_prev_avail, str) and raw_prev_avail.strip()
                else None
            )
            if (prev_rent, prev_net, prev_avail) != (
                current_rent,
                current_net,
                current_avail,
            ):
                prev_date = (
                    _extract_iso_date_prefix(existing_doc_data.get("first_seen_at"))
                    or _extract_iso_date_prefix(existing_doc_data.get("last_scraped_at"))
                    or _extract_iso_date_prefix(existing_doc_data.get("last_seen_at"))
                )
                if prev_date and prev_date != today_str:
                    history.append(
                        PriceHistoryEntry(
                            date=prev_date,
                            rent_monthly=prev_rent,
                            net_effective_rent=prev_net,
                            available_date=prev_avail,
                        ).model_dump()
                    )

    new_entry = PriceHistoryEntry(
        date=today_str,
        rent_monthly=current_rent,
        net_effective_rent=current_net,
        available_date=current_avail,
    ).model_dump()

    if not history:
        history.append(new_entry)
    else:
        last = history[-1]
        unchanged = (
            last.get("rent_monthly") == new_entry["rent_monthly"]
            and last.get("net_effective_rent") == new_entry["net_effective_rent"]
            and last.get("available_date") == new_entry["available_date"]
        )
        if not unchanged:
            if last.get("date") == today_str:
                history[-1] = new_entry
            else:
                history.append(new_entry)

    return history


def ingest_building_units_to_firestore(
    db: Any,
    engine: BaseScraperEngine,
    scraped_units: List[ScrapedUnitPayload],
) -> List[UnitDiffEvent]:
    """
    Synchronize scraped 2BR units for a single building with Firestore (`units` collection):
    1. Rejects any unpriced/placeholder unit (`rent_monthly` missing or < $1,000) before diffing or upserting.
    2. Fetches `units/{building_slug}_{sanitized_unit}` for each valid priced unit.
    3. Detects `IS_NEW`, `PRICE_DROP`, and `TARGET_WINDOW_MATCH` events.
    4. Upserts the unit with `merge=True`, updating pricing, availability, `is_active=True`,
       `last_scraped_at=now()`, and `last_seen_at=now()`, while strictly omitting `evaluations`
       and `dualEvaluation` so Zach and Ima's saved reviews are never overwritten.
    5. Outage Safety Guard: Marks previously active units `is_active=False` when either
       `len(valid_units) >= 1` OR the portal loaded cleanly without a bot-block/error and
       returned valid floorplan/unit markup (e.g., all floorplans are 'Call for Price').
    """
    building = engine.building
    units_col = db.collection("units")
    diff_events: List[UnitDiffEvent] = []
    active_doc_ids: Set[str] = set()
    now_iso = datetime.now(timezone.utc).isoformat()

    valid_units: List[ScrapedUnitPayload] = []
    for unit in scraped_units:
        if not is_valid_rent(unit.rent_monthly):
            logger.info(
                "Skipping unpriced/placeholder unit before Firestore upsert for %s: unit=%s rent=%r",
                building.name,
                unit.unit_number,
                unit.rent_monthly,
            )
            continue
        valid_units.append(unit)

    for unit in valid_units:
        sanitized_unit = sanitize_unit_number(unit.unit_number)
        doc_id = f"{building.slug}_{sanitized_unit}"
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
        payload["last_scraped_at"] = now_iso
        payload["last_seen_at"] = now_iso
        payload["first_seen_at"] = (
            (existing_data or {}).get("first_seen_at")
            or (existing_data or {}).get("last_scraped_at")
            or now_iso
        )
        payload["price_history"] = build_updated_price_history(
            existing_doc_data=existing_data,
            unit=unit,
            today_iso=now_iso[:10],
        )
        # Strictly guarantee `evaluations` and `dualEvaluation` are never overwritten
        payload.pop("evaluations", None)
        payload.pop("dualEvaluation", None)

        doc_ref.set(payload, merge=True)

    # Outage Safety Guard:
    # Deactivate missing/stale units when we scraped >= 1 priced unit OR when the portal
    # loaded cleanly without an error/bot-block and returned valid floorplan/unit HTML
    # (for example, when all listed floorplans are unpriced "Call for Price" templates).
    allow_deactivation = len(valid_units) >= 1 or (
        not engine.last_bot_blocked
        and (engine.last_portal_verified or engine.last_skipped_unpriced_count > 0)
    )

    if allow_deactivation:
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
                if existing_dict.get("is_baseline") is True:
                    continue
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
            if len(valid_units) == 0:
                logger.info(
                    "Marked %d stale unit(s) is_active=False for %s "
                    "(portal verified with 0 priced 2BR units; %d unpriced placeholder(s) skipped)",
                    deactivated_count,
                    building.name,
                    engine.last_skipped_unpriced_count,
                )
            else:
                logger.info(
                    "Marked %d delisted unit(s) is_active=False for %s",
                    deactivated_count,
                    building.name,
                )
    else:
        logger.warning(
            "Safety guard triggered for %s: 0 units parsed and portal not verified "
            "(bot_blocked=%s); preserving existing active units in Firestore.",
            building.name,
            engine.last_bot_blocked,
        )

    return diff_events


async def dispatch_pending_feedback_emails(
    db: Any,
    email_notifier: EmailNotifier,
    dry_run: bool = False,
) -> int:
    """
    Query Firestore `feedback` documents where `emailed_at == None` and email them
    to Zach via the existing SMTP notifier, then stamp `emailed_at`.
    """
    feedback_col = db.collection("feedback")
    if FieldFilter is not None:
        pending_docs = feedback_col.where(
            filter=FieldFilter("emailed_at", "==", None)
        ).stream()
    else:
        pending_docs = feedback_col.where("emailed_at", "==", None).stream()

    sent_count = 0
    for snap in pending_docs:
        data = snap.to_dict() or {}
        message = str(data.get("message") or "").strip()
        if not message:
            continue
        category = str(data.get("category") or "General").strip()
        sender_name = str(data.get("sender_name") or "Ima").strip()
        sender_email = str(data.get("sender_email") or "iottoduring@gmail.com").strip()
        recipient_email = str(
            data.get("recipient_email") or "zachary.zweibel@gmail.com"
        ).strip()
        page_url = str(data.get("page_url") or "").strip()
        created_at = str(data.get("created_at") or "").strip()

        if dry_run:
            logger.info(
                "[DRY-RUN] Would email pending feedback %s (%s) from %s to %s",
                snap.id,
                category,
                sender_email,
                recipient_email,
            )
            sent_count += 1
            continue

        ok = await asyncio.to_thread(
            email_notifier.send_feedback_email_sync,
            category=category,
            message=message,
            sender_name=sender_name,
            sender_email=sender_email,
            recipient_email=recipient_email,
            page_url=page_url,
            created_at=created_at,
        )
        if ok:
            feedback_col.document(snap.id).set(
                {"emailed_at": datetime.now(timezone.utc).isoformat()},
                merge=True,
            )
            sent_count += 1

    return sent_count


def _has_user_evaluations(doc_data: Dict[str, Any]) -> bool:
    """Return True if a Firestore unit document has any saved Zach/Ima reviews or scorecard data."""
    evals = doc_data.get("evaluations")
    if isinstance(evals, dict) and any(bool(v) for v in evals.values()):
        return True
    dual = doc_data.get("dualEvaluation")
    if isinstance(dual, dict):
        if dual.get("status") not in (None, "not_started"):
            return True
        if dual.get("vetoTriggered"):
            return True
    return False


def cleanup_unpriced_units(
    db: Any,
    dry_run: bool = False,
) -> Dict[str, int]:
    """
    Scan active Firestore `units` documents and eliminate unpriced / 'Call for Price'
    placeholder records (non-baseline units with `rent_monthly` missing or < $1,000).

    - Deletes unpriced placeholder docs that have no saved `evaluations` / `dualEvaluation`.
    - Marks unpriced docs `is_active = False` when user reviews are attached so review
      history is preserved.
    """
    units_col = db.collection("units")
    if FieldFilter is not None:
        active_docs = units_col.where(
            filter=FieldFilter("is_active", "==", True)
        ).stream()
    else:
        active_docs = units_col.where("is_active", "==", True).stream()

    now_iso = datetime.now(timezone.utc).isoformat()
    scanned = 0
    deleted = 0
    deactivated = 0
    skipped_baseline = 0

    for doc_snap in active_docs:
        scanned += 1
        data = doc_snap.to_dict() or {}
        if data.get("is_baseline") is True:
            skipped_baseline += 1
            continue

        rent = data.get("rent_monthly")
        if is_valid_rent(rent):
            continue

        has_evals = _has_user_evaluations(data)
        action = "DEACTIVATE (has reviews)" if has_evals else "DELETE (no reviews)"
        logger.info(
            "[%s] Unpriced unit %s (building=%s, unit=%s, rent_monthly=%r) -> %s",
            "DRY-RUN" if dry_run else "CLEANUP",
            doc_snap.id,
            data.get("building_slug"),
            data.get("unit_number"),
            rent,
            action,
        )

        if has_evals:
            if not dry_run:
                units_col.document(doc_snap.id).set(
                    {"is_active": False, "last_seen_at": now_iso},
                    merge=True,
                )
            deactivated += 1
        else:
            if not dry_run:
                units_col.document(doc_snap.id).delete()
            deleted += 1

    summary = {
        "scanned": scanned,
        "deleted": deleted,
        "deactivated": deactivated,
        "total_cleaned": deleted + deactivated,
        "skipped_baseline": skipped_baseline,
    }
    logger.info(
        "Unpriced cleanup complete (%s): scanned=%d, deleted=%d, deactivated=%d, skipped_baseline=%d",
        "DRY-RUN" if dry_run else "LIVE",
        scanned,
        deleted,
        deactivated,
        skipped_baseline,
    )
    return summary


async def run_all_scrapers(
    dry_run: bool = False,
    building_filter: Optional[str] = None,
    new_rochelle_only: bool = False,
    force_routes: bool = False,
    force_geo: bool = False,
) -> Dict[str, Any]:
    """
    Orchestrate scraping, diff-detection, Firestore persistence, and notifications
    across configured luxury properties.
    """
    clear_sightmap_cache()

    if new_rochelle_only:
        targets: List[BuildingTarget] = [
            TARGET_BUILDINGS[slug]
            for slug in NEW_ROCHELLE_TARGET_SLUGS
            if slug in TARGET_BUILDINGS
        ]
    else:
        targets = [
            b
            for slug, b in TARGET_BUILDINGS.items()
            if building_filter is None or slug == building_filter
        ]

    if not targets:
        raise ValueError(
            f"No target building matched criteria (filter={building_filter!r}, new_rochelle={new_rochelle_only}). "
            f"Available slugs: {', '.join(TARGET_BUILDINGS.keys())}"
        )

    db: Any = None
    if not dry_run:
        db = get_firestore_client()
    else:
        try:
            db = get_firestore_client()
        except Exception:
            db = None

    places_client = GooglePlacesClient()
    routes_client = GoogleRoutesClient()
    geo_client = GoogleGeoClient()
    all_scraped_units: List[tuple[BuildingTarget, ScrapedUnitPayload]] = []
    all_diff_events: List[UnitDiffEvent] = []
    building_status_records: List[Dict[str, Any]] = []
    building_errors: Dict[str, str] = {}

    for building in targets:
        google_review: Optional[GooglePlaceReview] = None
        try:
            google_review = await enrich_building_google_reviews(
                building=building,
                db=db,
                client=places_client,
                dry_run=dry_run,
            )
        except Exception as exc:
            logger.warning("Places enrichment failed for %s: %s", building.name, exc)

        commute_info: Optional[BuildingCommute] = None
        try:
            commute_info = await enrich_building_routes(
                building=building,
                db=db,
                client=routes_client,
                dry_run=dry_run,
                force=force_routes,
            )
        except Exception as exc:
            logger.warning("Routes enrichment failed for %s: %s", building.name, exc)

        geo_info: Optional[BuildingGeo] = None
        try:
            geo_info = await enrich_building_geo(
                building=building,
                db=db,
                client=geo_client,
                dry_run=dry_run,
                force=force_geo,
            )
        except Exception as exc:
            logger.warning("Geo enrichment failed for %s: %s", building.name, exc)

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

            # Determine extraction status & flags
            rents = [u.rent_monthly for u in scraped_units if u.rent_monthly is not None]
            min_rent = min(rents) if rents else None
            max_rent = max(rents) if rents else None

            if len(scraped_units) > 0:
                status_label = "OK"
                notes = _get_building_tech_note(building)
                if engine.last_skipped_unpriced_count > 0:
                    notes = f"{notes} ({engine.last_skipped_unpriced_count} unpriced skipped)"
            elif engine.last_bot_blocked:
                status_label = "BLOCKED"
                notes = "Cloudflare Anti-Bot Challenge"
            elif engine.last_skipped_unpriced_count > 0:
                status_label = "0 Units"
                notes = f"0 priced 2BR ({engine.last_skipped_unpriced_count} unpriced placeholder skipped)"
            else:
                status_label = "0 Units"
                notes = "No active 2BR inventory on portal"

            building_status_records.append(
                {
                    "building": building,
                    "status": status_label,
                    "count": len(scraped_units),
                    "min_rent": min_rent,
                    "max_rent": max_rent,
                    "notes": notes,
                    "google_review": google_review,
                    "commute": commute_info,
                    "geo": geo_info,
                }
            )

        except Exception as exc:
            logger.exception(
                "Isolated error while scraping %s (%s): %s",
                building.name,
                building.scraper_engine,
                exc,
            )
            building_errors[building.slug] = str(exc)
            status_label = "BLOCKED" if "bot" in str(exc).lower() or "cloudflare" in str(exc).lower() else "FAILED"
            building_status_records.append(
                {
                    "building": building,
                    "status": status_label,
                    "count": 0,
                    "min_rent": None,
                    "max_rent": None,
                    "notes": str(exc)[:40],
                    "google_review": google_review,
                    "commute": commute_info,
                    "geo": geo_info,
                }
            )

    webhook_notifier = WebhookNotifier()
    dispatched_webhooks = await webhook_notifier.dispatch_events(
        all_diff_events, dry_run=dry_run
    )

    email_notifier = EmailNotifier()
    dispatched_emails = await email_notifier.dispatch_events(
        all_diff_events, dry_run=dry_run
    )

    if db is not None:
        await dispatch_pending_feedback_emails(
            db=db,
            email_notifier=email_notifier,
            dry_run=dry_run,
        )

    _print_run_summary(
        all_scraped_units=all_scraped_units,
        all_diff_events=all_diff_events,
        building_status_records=building_status_records,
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


def _get_building_tech_note(building: BuildingTarget) -> str:
    """Provide descriptive metadata notes for the summary table."""
    if building.sightmap_embed_id and building.scraper_engine in ("rentcafe", "bozzuto", "custom"):
        return f"SightMap ({building.sightmap_embed_id})"
    if building.slug == "the-millennia":
        return "AppFolio Ingestion"
    if building.slug == "the-alary":
        return "Custom DOM (Live Unit Cards)"
    if building.slug == "allen-modern":
        return "RentCafe / SecureCafe Cards"
    if building.slug == "the-rockwell":
        return "RealPage Portal / Layout"
    if building.slug == "the-illustrator":
        return "RealPage / DOM Layout"
    if building.slug == "the-huguenot":
        return "Knickerbocker 2BR Layout"
    if building.slug == "the-standard-new-rochelle":
        return "Davis 2BR Layout"
    if building.slug == "skyline-new-rochelle":
        return "RentCafe / Perq Cards"
    if building.slug == "shearwood-station":
        return "RentCafe / RealPage Widget"
    return f"{building.scraper_engine.title()} Engine"


def _print_run_summary(
    all_scraped_units: List[tuple[BuildingTarget, ScrapedUnitPayload]],
    all_diff_events: List[UnitDiffEvent],
    building_status_records: List[Dict[str, Any]],
    building_errors: Dict[str, str],
    dry_run: bool,
    webhook_alerts: int = 0,
    email_alerts: int = 0,
) -> None:
    """Log formatted terminal summary tables of building status and 2BR unit listings."""
    mode_label = "DRY-RUN (Zero Firestore Writes)" if dry_run else "PRODUCTION"
    print(f"\n==================== Westchester Rentals Scraper Summary [{mode_label}] ====================")

    # 1. High-level Building Status Table
    print(
        f"{'Building Name':<22} | {'Status':<8} | {'Google Rating':<14} | {'Commute (230P / Saks / Walk)':<30} | "
        f"{'Geo / Street View':<22} | {'2BR Units':<9} | {'2BR Price Range':<20} | {'Notes / Flags'}"
    )
    print("-" * 167)
    for rec in building_status_records:
        b = rec["building"]
        st = rec["status"]
        cnt = str(rec["count"])
        if rec["min_rent"] and rec["max_rent"]:
            if rec["min_rent"] == rec["max_rent"]:
                price_range = f"${rec['min_rent']:,.0f}"
            else:
                price_range = f"${rec['min_rent']:,.0f} - ${rec['max_rent']:,.0f}"
        elif rec["min_rent"]:
            price_range = f"From ${rec['min_rent']:,.0f}"
        else:
            price_range = "N/A"

        rev = rec.get("google_review")
        if rev and rev.rating is not None:
            count_str = f"({rev.review_count})" if rev.review_count is not None else ""
            google_str = f"⭐ {rev.rating:.1f} {count_str}".strip()
        else:
            google_str = "N/A"

        commute = rec.get("commute")
        if commute:
            p230 = (
                f"{commute.commute_230_park_minutes}m"
                if commute.commute_230_park_minutes is not None
                else "--"
            )
            psaks = (
                f"{commute.commute_saks_minutes}m"
                if commute.commute_saks_minutes is not None
                else "--"
            )
            pwalk = (
                f"{commute.station_walk_minutes}m"
                if commute.station_walk_minutes is not None
                else "--"
            )
            commute_str = f"230P:{p230} | Saks:{psaks} | Stn:{pwalk}"
        else:
            commute_str = "N/A"

        geo = rec.get("geo")
        if geo and geo.latitude is not None and geo.longitude is not None:
            sv_mark = "✓" if geo.has_street_view else "✗"
            geo_str = f"{geo.latitude:.4f},{geo.longitude:.4f} (SV:{sv_mark})"
        else:
            geo_str = "N/A"

        notes = rec["notes"]
        print(
            f"{b.name[:22]:<22} | {st:<8} | {google_str:<14} | {commute_str:<30} | {geo_str:<22} | {cnt:<9} | {price_range:<20} | {notes}"
        )
    print("-" * 167)

    # 2. Detailed 2BR Unit Extraction Table
    if all_scraped_units:
        print(f"\n{'Building':<22} | {'Unit':<8} | {'Layout':<10} | {'SqFt':<6} | {'Rent/Mo':<10} | {'Net Rent':<10} | {'Available':<12} | {'Events'}")
        print("-" * 95)
        event_map: Dict[str, UnitDiffEvent] = {
            f"{ev.building.slug}_{sanitize_unit_number(ev.unit.unit_number)}": ev for ev in all_diff_events
        }
        for building, unit in all_scraped_units:
            key = f"{building.slug}_{sanitize_unit_number(unit.unit_number)}"
            ev = event_map.get(key)
            ev_str = ", ".join(ev.events) if ev and ev.events else "-"
            sqft_str = str(unit.sqft) if unit.sqft else "N/A"
            rent_str = f"${unit.rent_monthly:,.0f}" if unit.rent_monthly else "N/A"
            net_str = (
                f"${unit.net_effective_rent:,.0f}" if unit.net_effective_rent else "N/A"
            )
            avail_str = (
                unit.available_date.isoformat() if unit.available_date else "None"
            )
            print(
                f"{building.name[:22]:<22} | {unit.unit_number:<8} | {unit.layout:<10} | {sqft_str:<6} | "
                f"{rent_str:<10} | {net_str:<10} | {avail_str:<12} | {ev_str}"
            )
        print("-" * 95)

    target_matches = sum(1 for ev in all_diff_events if ev.in_target_april_window)
    print(
        f"\nTotal Buildings Targeted: {len(building_status_records)} | "
        f"Total 2BR Units Extracted: {len(all_scraped_units)} | "
        f"April 15-30, 2027 Matches: {target_matches} | "
        f"Building Errors / Blocked: {sum(1 for r in building_status_records if r['status'] in ('BLOCKED', 'FAILED'))}\n"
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
    parser.add_argument(
        "--new-rochelle",
        "-nr",
        action="store_true",
        help="Run scrapers exclusively for the 16 target New Rochelle luxury buildings.",
    )
    parser.add_argument(
        "--force-routes",
        action="store_true",
        help="Force recomputation of Google Routes transit and walk times, bypassing 30-day cache.",
    )
    parser.add_argument(
        "--force-geo",
        action="store_true",
        help="Force re-lookup of Google coordinates and Street View metadata, bypassing Firestore cache.",
    )
    parser.add_argument(
        "--cleanup-unpriced",
        action="store_true",
        help=(
            "Query active Firestore units and deactivate/delete non-baseline records "
            "missing a valid monthly rent (e.g. 'Call for Price' placeholders)."
        ),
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

    if args.cleanup_unpriced:
        db = get_firestore_client()
        result = cleanup_unpriced_units(db, dry_run=args.dry_run)
        mode = "DRY-RUN" if args.dry_run else "PRODUCTION"
        print(
            f"\nFirestore Unpriced Units Cleanup [{mode}]: "
            f"scanned={result['scanned']} | deleted={result['deleted']} | "
            f"deactivated={result['deactivated']} | skipped_baseline={result['skipped_baseline']}\n"
        )
        return 0

    summary = asyncio.run(
        run_all_scrapers(
            dry_run=args.dry_run,
            building_filter=args.building,
            new_rochelle_only=args.new_rochelle,
            force_routes=args.force_routes,
            force_geo=args.force_geo,
        )
    )
    if summary["total_2br_units"] == 0:
        if args.building is not None and summary["buildings_failed"] == 0:
            logger.info(
                "No priced 2BR units currently available for %s.", args.building
            )
            return 0
        logger.error("No 2BR units were parsed across target buildings.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

