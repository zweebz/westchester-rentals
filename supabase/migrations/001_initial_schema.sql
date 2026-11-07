-- ============================================================================
-- Migration: 001_initial_schema.sql
-- Project: westchester-rentals (Zachary & Ima 2BR Apartment Tracker)
-- Description: Relational schema for Westchester luxury buildings, 2BR units,
--              and dual-reviewer (Zach & Ima) evaluations.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ----------------------------------------------------------------------------
-- 1. buildings
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS buildings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT UNIQUE NOT NULL,
  slug TEXT UNIQUE NOT NULL,
  city TEXT NOT NULL CHECK (
    city IN (
      'New Rochelle',
      'White Plains',
      'Yonkers',
      'Mount Vernon',
      'Mamaroneck',
      'Harrison'
    )
  ),
  address TEXT NOT NULL,
  metro_north_station TEXT NOT NULL,
  metro_north_line TEXT NOT NULL CHECK (
    metro_north_line IN (
      'New Haven Line',
      'Harlem Line',
      'Hudson Line'
    )
  ),
  walk_time_minutes INTEGER NOT NULL CHECK (walk_time_minutes >= 0),
  pet_policy TEXT DEFAULT 'Cats allowed',
  parking_monthly_fee NUMERIC NULL,
  amenity_fee_annual NUMERIC NULL,
  website_url TEXT NOT NULL,
  scraper_engine TEXT NOT NULL CHECK (
    scraper_engine IN (
      'rentcafe',
      'realpage',
      'bozzuto',
      'avalon',
      'custom'
    )
  ),
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_buildings_city ON buildings (city);
CREATE INDEX IF NOT EXISTS idx_buildings_metro_north_line ON buildings (metro_north_line);
CREATE INDEX IF NOT EXISTS idx_buildings_scraper_engine ON buildings (scraper_engine);

-- ----------------------------------------------------------------------------
-- 2. units
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS units (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  building_id UUID NOT NULL REFERENCES buildings(id) ON DELETE CASCADE,
  unit_number TEXT NOT NULL,
  layout TEXT NOT NULL,
  bedrooms INTEGER NOT NULL DEFAULT 2,
  bathrooms NUMERIC NOT NULL DEFAULT 2,
  sqft INTEGER NULL,
  rent_monthly NUMERIC NULL,
  gross_rent NUMERIC NULL,
  net_effective_rent NUMERIC NULL,
  concession_notes TEXT NULL,
  available_date DATE NULL,
  floorplan_name TEXT NULL,
  direct_url TEXT NOT NULL,
  is_active BOOLEAN DEFAULT true,
  first_seen_at TIMESTAMPTZ DEFAULT now(),
  last_seen_at TIMESTAMPTZ DEFAULT now(),
  CONSTRAINT uq_units_building_unit_floorplan
    UNIQUE NULLS NOT DISTINCT (building_id, unit_number, floorplan_name)
);

CREATE INDEX IF NOT EXISTS idx_units_building_id ON units (building_id);
CREATE INDEX IF NOT EXISTS idx_units_is_active ON units (is_active);
CREATE INDEX IF NOT EXISTS idx_units_available_date ON units (available_date);
CREATE INDEX IF NOT EXISTS idx_units_rent_monthly ON units (rent_monthly);

-- ----------------------------------------------------------------------------
-- 3. evaluations
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS evaluations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  unit_id UUID NOT NULL REFERENCES units(id) ON DELETE CASCADE,
  building_id UUID NOT NULL REFERENCES buildings(id) ON DELETE CASCADE,
  reviewer TEXT NOT NULL CHECK (reviewer IN ('Zach', 'Ima')),
  rating INTEGER CHECK (rating BETWEEN 1 AND 5),
  status TEXT DEFAULT 'Shortlist' CHECK (
    status IN (
      'Shortlist',
      'Tour Requested',
      'Toured',
      'Applied',
      'Rejected'
    )
  ),
  notes TEXT DEFAULT '',
  updated_at TIMESTAMPTZ DEFAULT now(),
  CONSTRAINT uq_evaluations_unit_reviewer UNIQUE (unit_id, reviewer)
);

CREATE INDEX IF NOT EXISTS idx_evaluations_unit_id ON evaluations (unit_id);
CREATE INDEX IF NOT EXISTS idx_evaluations_building_id ON evaluations (building_id);
CREATE INDEX IF NOT EXISTS idx_evaluations_reviewer ON evaluations (reviewer);
CREATE INDEX IF NOT EXISTS idx_evaluations_status ON evaluations (status);

-- Automatic updated_at maintenance trigger for evaluations
CREATE OR REPLACE FUNCTION update_evaluations_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_evaluations_updated_at ON evaluations;
CREATE TRIGGER trg_evaluations_updated_at
  BEFORE UPDATE ON evaluations
  FOR EACH ROW
  EXECUTE FUNCTION update_evaluations_updated_at();

