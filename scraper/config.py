"""
Configuration & Target Building Registry for Westchester Rentals Scraper.

Defines the search criteria for Zachary & Ima's apartment hunt:
- Layouts: ['2 Bedroom', '2BR']
- Target move-in window: April 2027 (specifically April 15 - April 30, 2027)
- Pet filter: Cat-friendly (2 cats allowed)
- Target luxury properties across Westchester County (persisted in Google Cloud Firestore)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Literal

ScraperEngineType = Literal["rentcafe", "realpage", "bozzuto", "avalon", "custom"]
WestchesterCity = Literal[
    "New Rochelle",
    "White Plains",
    "Yonkers",
    "Mount Vernon",
    "Mamaroneck",
    "Harrison",
    "Port Chester",
    "Pelham",
]
MetroNorthLine = Literal["New Haven Line", "Harlem Line", "Hudson Line"]


@dataclass(frozen=True)
class PetFilter:
    """Cat-friendly requirements for Zachary & Ima (2 cats)."""

    cats_allowed: bool = True
    min_cats_allowed: int = 2
    required_policy_label: str = "Cats allowed (up to 2 cats)"


@dataclass(frozen=True)
class SearchCriteria:
    """Target apartment criteria for the April 2027 move-in window."""

    layouts: List[str] = field(
        default_factory=lambda: ["2 Bedroom", "2BR", "2BR / 2BA", "2BR / 1BA"]
    )
    target_bedrooms: int = 2
    target_move_in_month: str = "2027-04"
    move_in_window_start: date = date(2027, 4, 15)
    move_in_window_end: date = date(2027, 4, 30)
    broader_month_start: date = date(2027, 4, 1)
    broader_month_end: date = date(2027, 4, 30)
    pet_filter: PetFilter = field(default_factory=PetFilter)


@dataclass(frozen=True)
class BuildingTarget:
    """Metadata and scraping configuration for a tracked luxury building."""

    name: str
    slug: str
    city: WestchesterCity
    address: str
    station: str
    line: MetroNorthLine
    walk_time_minutes: int
    peak_commute_minutes: int
    website_url: str
    scraper_engine: ScraperEngineType
    pet_policy: str = "Cats allowed (up to 2 cats)"
    parking_monthly_fee: float | None = None
    amenity_fee_annual: float | None = None


SEARCH_CRITERIA = SearchCriteria()

ALERT_RECIPIENTS: List[str] = [
    "zachary.zweibel@gmail.com",
    # "iottoduring@gmail.com",  # Temporarily commented out
]

TARGET_BUILDINGS: Dict[str, BuildingTarget] = {
    "360-huguenot": BuildingTarget(
        name="360 Huguenot",
        slug="360-huguenot",
        city="New Rochelle",
        address="360 Huguenot St, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=5,
        peak_commute_minutes=33,
        website_url="https://360huguenot.com/floorplans/",
        scraper_engine="rentcafe",
        parking_monthly_fee=250.0,
        amenity_fee_annual=600.0,
    ),
    "the-millennia": BuildingTarget(
        name="The Millennia",
        slug="the-millennia",
        city="New Rochelle",
        address="20 Burling Ln, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=7,
        peak_commute_minutes=33,
        website_url="https://www.millennianr.com/availability",
        scraper_engine="realpage",
        parking_monthly_fee=225.0,
        amenity_fee_annual=500.0,
    ),
    "stella-new-rochelle": BuildingTarget(
        name="Stella",
        slug="stella-new-rochelle",
        city="New Rochelle",
        address="10 LeCount Pl, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=4,
        peak_commute_minutes=33,
        website_url="https://www.rentstella.com/sightmap/",
        scraper_engine="rentcafe",
        parking_monthly_fee=275.0,
        amenity_fee_annual=750.0,
    ),
    "3thirty3": BuildingTarget(
        name="3THIRTY3",
        slug="3thirty3",
        city="New Rochelle",
        address="333 Huguenot St, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=6,
        peak_commute_minutes=33,
        website_url="https://www.3thirty3apts.com/floorplans",
        scraper_engine="rentcafe",
        parking_monthly_fee=250.0,
        amenity_fee_annual=650.0,
    ),
    "two-clinton-park": BuildingTarget(
        name="Two Clinton Park",
        slug="two-clinton-park",
        city="New Rochelle",
        address="28 South Division St, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=6,
        peak_commute_minutes=33,
        website_url="https://www.two.clintonpark.com/floor-plans/",
        scraper_engine="bozzuto",
        parking_monthly_fee=275.0,
        amenity_fee_annual=750.0,
    ),
    "the-continuum": BuildingTarget(
        name="The Continuum",
        slug="the-continuum",
        city="White Plains",
        address="55 Bank St, White Plains, NY 10606",
        station="White Plains",
        line="Harlem Line",
        walk_time_minutes=3,
        peak_commute_minutes=35,
        website_url="https://continuumwhiteplains.com/floorplans/",
        scraper_engine="rentcafe",
        parking_monthly_fee=260.0,
        amenity_fee_annual=700.0,
    ),
    "25-north-lex": BuildingTarget(
        name="25 North Lex",
        slug="25-north-lex",
        city="White Plains",
        address="25 N Lexington Ave, White Plains, NY 10601",
        station="White Plains",
        line="Harlem Line",
        walk_time_minutes=2,
        peak_commute_minutes=35,
        website_url="https://25northlex.com/apartments/",
        scraper_engine="custom",
        parking_monthly_fee=275.0,
        amenity_fee_annual=750.0,
    ),
    "sawyer-place": BuildingTarget(
        name="Sawyer Place",
        slug="sawyer-place",
        city="Yonkers",
        address="45 Main St, Yonkers, NY 10701",
        station="Yonkers",
        line="Hudson Line",
        walk_time_minutes=5,
        peak_commute_minutes=31,
        website_url="https://www.livesawyerplace.com/floorplans",
        scraper_engine="rentcafe",
        parking_monthly_fee=200.0,
        amenity_fee_annual=500.0,
    ),
    "avalon-harrison": BuildingTarget(
        name="Avalon Harrison",
        slug="avalon-harrison",
        city="Harrison",
        address="77 Halstead Ave, Harrison, NY 10528",
        station="Harrison",
        line="New Haven Line",
        walk_time_minutes=1,
        peak_commute_minutes=40,
        website_url="https://www.avaloncommunities.com/new-york/harrison-apartments/avalon-harrison/",
        scraper_engine="avalon",
        parking_monthly_fee=175.0,
        amenity_fee_annual=600.0,
    ),
    "the-mason-mamaroneck": BuildingTarget(
        name="The Mason Mamaroneck",
        slug="the-mason-mamaroneck",
        city="Mamaroneck",
        address="266 Mamaroneck Ave, Mamaroneck, NY 10543",
        station="Mamaroneck",
        line="New Haven Line",
        walk_time_minutes=8,
        peak_commute_minutes=38,
        website_url="https://www.rentthemason.com/floorplans",
        scraper_engine="realpage",
        parking_monthly_fee=200.0,
        amenity_fee_annual=550.0,
    ),
    "the-leaf-new-rochelle": BuildingTarget(
        name="The Leaf",
        slug="the-leaf-new-rochelle",
        city="New Rochelle",
        address="33 LeCount Pl, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=4,
        peak_commute_minutes=33,
        website_url="https://theleafnewrochelle.com/floorplans/",
        scraper_engine="realpage",
        parking_monthly_fee=250.0,
        amenity_fee_annual=1260.0,
    ),
}
