-- ============================================================================
-- Seed: supabase/seed.sql
-- Description: Pre-populates the 10 target luxury apartment buildings across
--              Westchester County for Zachary & Ima's April 2027 search.
-- ============================================================================

INSERT INTO buildings (
  name,
  slug,
  city,
  address,
  metro_north_station,
  metro_north_line,
  walk_time_minutes,
  pet_policy,
  parking_monthly_fee,
  amenity_fee_annual,
  website_url,
  scraper_engine
)
VALUES
  (
    '360 Huguenot',
    '360-huguenot',
    'New Rochelle',
    '360 Huguenot St, New Rochelle, NY 10801',
    'New Rochelle',
    'New Haven Line',
    5,
    'Cats allowed (up to 2 cats)',
    250,
    600,
    'https://www.360huguenot.com/',
    'rentcafe'
  ),
  (
    'The Millennia',
    'the-millennia',
    'New Rochelle',
    '20 Burling Ln, New Rochelle, NY 10801',
    'New Rochelle',
    'New Haven Line',
    7,
    'Cats allowed (up to 2 cats)',
    225,
    500,
    'https://www.millennianr.com/details',
    'realpage'
  ),
  (
    'Stella',
    'stella-new-rochelle',
    'New Rochelle',
    '10 LeCount Pl, New Rochelle, NY 10801',
    'New Rochelle',
    'New Haven Line',
    4,
    'Cats allowed (up to 2 cats)',
    275,
    750,
    'https://www.stellanewrochelle.com/',
    'rentcafe'
  ),
  (
    '3THIRTY3',
    '3thirty3',
    'New Rochelle',
    '333 Huguenot St, New Rochelle, NY 10801',
    'New Rochelle',
    'New Haven Line',
    6,
    'Cats allowed (up to 2 cats)',
    250,
    650,
    'https://www.3thirty3nr.com/',
    'rentcafe'
  ),
  (
    'Two Clinton Park',
    'two-clinton-park',
    'New Rochelle',
    '28 South Division St, New Rochelle, NY 10801',
    'New Rochelle',
    'New Haven Line',
    6,
    'Cats allowed (up to 2 cats)',
    275,
    750,
    'https://www.clintonparknr.com/',
    'bozzuto'
  ),
  (
    'The Continuum',
    'the-continuum',
    'White Plains',
    '55 Bank St, White Plains, NY 10606',
    'White Plains',
    'Harlem Line',
    3,
    'Cats allowed (up to 2 cats)',
    260,
    700,
    'https://www.thecontinuumwp.com/',
    'rentcafe'
  ),
  (
    '25 North Lex',
    '25-north-lex',
    'White Plains',
    '25 N Lexington Ave, White Plains, NY 10601',
    'White Plains',
    'Harlem Line',
    2,
    'Cats allowed (up to 2 cats)',
    275,
    750,
    'https://www.25northlex.com/',
    'custom'
  ),
  (
    'Sawyer Place',
    'sawyer-place',
    'Yonkers',
    '45 Main St, Yonkers, NY 10701',
    'Yonkers',
    'Hudson Line',
    5,
    'Cats allowed (up to 2 cats)',
    200,
    500,
    'https://www.livesawyerplace.com/',
    'rentcafe'
  ),
  (
    'Avalon Harrison',
    'avalon-harrison',
    'Harrison',
    '77 Halstead Ave, Harrison, NY 10528',
    'Harrison',
    'New Haven Line',
    1,
    'Cats allowed (up to 2 cats)',
    175,
    600,
    'https://www.avaloncommunities.com/new-york/harrison-apartments/avalon-harrison/',
    'avalon'
  ),
  (
    'The Mason Mamaroneck',
    'the-mason-mamaroneck',
    'Mamaroneck',
    '266 Mamaroneck Ave, Mamaroneck, NY 10543',
    'Mamaroneck',
    'New Haven Line',
    8,
    'Cats allowed (up to 2 cats)',
    200,
    550,
    'https://www.themasonmamaroneck.com/',
    'realpage'
  )
ON CONFLICT (slug) DO UPDATE SET
  name = EXCLUDED.name,
  city = EXCLUDED.city,
  address = EXCLUDED.address,
  metro_north_station = EXCLUDED.metro_north_station,
  metro_north_line = EXCLUDED.metro_north_line,
  walk_time_minutes = EXCLUDED.walk_time_minutes,
  pet_policy = EXCLUDED.pet_policy,
  parking_monthly_fee = EXCLUDED.parking_monthly_fee,
  amenity_fee_annual = EXCLUDED.amenity_fee_annual,
  website_url = EXCLUDED.website_url,
  scraper_engine = EXCLUDED.scraper_engine;

