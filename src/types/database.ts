export type WestchesterCity =
  | "New Rochelle"
  | "White Plains"
  | "Yonkers"
  | "Mount Vernon"
  | "Mamaroneck"
  | "Harrison"
  | "Port Chester"
  | "Pelham";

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

export type ReviewerKey = "zach" | "ima";

export type ReviewerDisplayName = "Zach" | "Ima";

export type EvaluationStatus =
  | "Shortlist"
  | "Tour Requested"
  | "Toured"
  | "Applied"
  | "Rejected";

export interface ReviewerEvaluation {
  rating: number;
  status: EvaluationStatus;
  notes: string;
  updated_at: string;
}

export interface Building {
  slug: string;
  name: string;
  address: string;
  city: WestchesterCity;
  station: string;
  line: MetroNorthLine;
  walk_time_minutes: number;
  peak_commute_minutes: number;
  pet_policy: string;
  parking_monthly_fee: number | null;
  amenity_fee_annual: number | null;
  website_url: string;
  scraper_engine: ScraperEngine;
}

export interface Unit {
  /** Deterministic Firestore document ID: `{building_slug}_{unit_number}` */
  id: string;
  building_slug: string;
  unit_number: string;
  layout: string;
  bedrooms: number;
  bathrooms: number;
  sqft: number | null;
  rent_monthly: number | null;
  gross_rent?: number | null;
  net_effective_rent: number | null;
  concession_notes?: string | null;
  available_date: string | null;
  floorplan_name?: string | null;
  is_active: boolean;
  direct_url: string;
  evaluations?: {
    zach?: ReviewerEvaluation;
    ima?: ReviewerEvaluation;
  };
}

export type UnitSortOption =
  | "rent_asc"
  | "rent_desc"
  | "total_fees_asc"
  | "total_fees_desc"
  | "price_sqft_asc"
  | "price_sqft_desc"
  | "sqft_desc"
  | "sqft_asc";

export interface FilterState {
  cities: WestchesterCity[];
  line: MetroNorthLine | "ALL";
  maxWalkMinutes: number;
  aprilWindowOnly: boolean;
  mutualShortlistOnly: boolean;
  selectedBuildingSlug: string | null;
  sortBy: UnitSortOption;
}
