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

NEW_ROCHELLE_TARGET_SLUGS: List[str] = [
    "360-huguenot",
    "the-millennia",
    "stella-new-rochelle",
    "one-clinton-park",
    "two-clinton-park",
    "3thirty3",
    "encore-new-rochelle",
    "the-alary",
    "modera-new-rochelle",
    "allen-modern",
    "the-rockwell",
    "the-illustrator",
    "the-huguenot",
    "the-standard-new-rochelle",
    "skyline-new-rochelle",
    "shearwood-station",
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
    "one-clinton-park": BuildingTarget(
        name="One Clinton Park",
        slug="one-clinton-park",
        city="New Rochelle",
        address="55 Clinton Pl, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=7,
        peak_commute_minutes=33,
        website_url="https://www.one.clintonpark.com/floor-plans/",
        scraper_engine="bozzuto",
        parking_monthly_fee=275.0,
        amenity_fee_annual=750.0,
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
    "encore-new-rochelle": BuildingTarget(
        name="Encore",
        slug="encore-new-rochelle",
        city="New Rochelle",
        address="325 Huguenot St, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=6,
        peak_commute_minutes=33,
        website_url="https://www.encore325.com/floorplans",
        scraper_engine="rentcafe",
        parking_monthly_fee=250.0,
        amenity_fee_annual=650.0,
    ),
    "the-alary": BuildingTarget(
        name="The Alary",
        slug="the-alary",
        city="New Rochelle",
        address="33 Westchester Pl, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=6,
        peak_commute_minutes=33,
        website_url="https://www.alarywestchester.com/availability",
        scraper_engine="custom",
        parking_monthly_fee=250.0,
        amenity_fee_annual=700.0,
    ),
    "modera-new-rochelle": BuildingTarget(
        name="Modera New Rochelle",
        slug="modera-new-rochelle",
        city="New Rochelle",
        address="111 Centre Ave, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=7,
        peak_commute_minutes=33,
        website_url="https://www.moderanewrochelle.com/floorplans",
        scraper_engine="custom",
        parking_monthly_fee=260.0,
        amenity_fee_annual=700.0,
    ),
    "allen-modern": BuildingTarget(
        name="Allen Modern Apartments",
        slug="allen-modern",
        city="New Rochelle",
        address="247 North Ave, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=3,
        peak_commute_minutes=33,
        website_url="https://lcor.securecafe.com/onlineleasing/allenny/floorplans",
        scraper_engine="rentcafe",
        parking_monthly_fee=250.0,
        amenity_fee_annual=600.0,
    ),
    "the-rockwell": BuildingTarget(
        name="The Rockwell",
        slug="the-rockwell",
        city="New Rochelle",
        address="583 North Ave, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=10,
        peak_commute_minutes=33,
        website_url="https://livetherockwell.com/floor-plans/",
        scraper_engine="realpage",
        parking_monthly_fee=225.0,
        amenity_fee_annual=550.0,
    ),
    "the-illustrator": BuildingTarget(
        name="The Illustrator",
        slug="the-illustrator",
        city="New Rochelle",
        address="600 North Ave, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=11,
        peak_commute_minutes=33,
        website_url="https://www.livetheillustrator.com/availability",
        scraper_engine="realpage",
        parking_monthly_fee=225.0,
        amenity_fee_annual=550.0,
    ),
    "the-huguenot": BuildingTarget(
        name="The Huguenot",
        slug="the-huguenot",
        city="New Rochelle",
        address="387 Huguenot St, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=5,
        peak_commute_minutes=33,
        website_url="https://www.the-huguenot.com/",
        scraper_engine="custom",
        parking_monthly_fee=200.0,
        amenity_fee_annual=0.0,
    ),
    "the-standard-new-rochelle": BuildingTarget(
        name="The Standard",
        slug="the-standard-new-rochelle",
        city="New Rochelle",
        address="50 LeCount Pl, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=4,
        peak_commute_minutes=33,
        website_url="https://www.thestandardnr.com/floorplans",
        scraper_engine="rentcafe",
        parking_monthly_fee=250.0,
        amenity_fee_annual=650.0,
    ),
    "skyline-new-rochelle": BuildingTarget(
        name="Skyline New Rochelle",
        slug="skyline-new-rochelle",
        city="New Rochelle",
        address="40 Memorial Hwy, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=5,
        peak_commute_minutes=33,
        website_url="https://www.harborgroupmanagement.com/apartments/ny/new-rochelle/skyline-new-rochelle/floor-plans",
        scraper_engine="rentcafe",
        parking_monthly_fee=225.0,
        amenity_fee_annual=500.0,
    ),
    "shearwood-station": BuildingTarget(
        name="Shearwood Station",
        slug="shearwood-station",
        city="New Rochelle",
        address="1 Shearwood Pl, New Rochelle, NY 10801",
        station="New Rochelle",
        line="New Haven Line",
        walk_time_minutes=4,
        peak_commute_minutes=33,
        website_url="https://www.shearwoodstation.com/floorplans",
        scraper_engine="rentcafe",
        parking_monthly_fee=225.0,
        amenity_fee_annual=550.0,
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
        website_url="https://www.sawyerplaceny.com/floor-plans",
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
        scraper_engine="rentcafe",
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
