export type WestchesterCity =
  | "New Rochelle"
  | "White Plains"
  | "Yonkers"
  | "Mount Vernon"
  | "Mamaroneck"
  | "Harrison";

export type MetroNorthLine =
  | "New Haven Line"
  | "Harlem Line"
  | "Hudson Line";

export type ScraperEngine =
  | "rentcafe"
  | "realpage"
  | "bozzuto"
  | "avalon"
  | "custom";

export type Reviewer = "Zach" | "Ima";

export type EvaluationStatus =
  | "Shortlist"
  | "Tour Requested"
  | "Toured"
  | "Applied"
  | "Rejected";

export interface Building {
  id: string;
  name: string;
  slug: string;
  city: WestchesterCity;
  address: string;
  metro_north_station: string;
  metro_north_line: MetroNorthLine;
  walk_time_minutes: number;
  pet_policy: string;
  parking_monthly_fee: number | null;
  amenity_fee_annual: number | null;
  website_url: string;
  scraper_engine: ScraperEngine;
  created_at: string;
}

export interface Unit {
  id: string;
  building_id: string;
  unit_number: string;
  layout: string;
  bedrooms: number;
  bathrooms: number;
  sqft: number | null;
  rent_monthly: number | null;
  gross_rent: number | null;
  net_effective_rent: number | null;
  concession_notes: string | null;
  available_date: string | null;
  floorplan_name: string | null;
  direct_url: string;
  is_active: boolean;
  first_seen_at: string;
  last_seen_at: string;
}

export interface Evaluation {
  id: string;
  unit_id: string;
  building_id: string;
  reviewer: Reviewer;
  rating: number | null;
  status: EvaluationStatus;
  notes: string;
  updated_at: string;
}

