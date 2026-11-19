export type WestchesterCity =
  | "New Rochelle"
  | "White Plains"
  | "Yonkers"
  | "Mount Vernon"
  | "Mamaroneck"
  | "Harrison"
  | "Port Chester"
  | "Pelham";

export type BuildingCity = WestchesterCity | "Long Island City";

export type MetroNorthLine =
  | "New Haven Line"
  | "Harlem Line"
  | "Hudson Line";

export type TransitLine = MetroNorthLine | "NYC Subway";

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

export type VetoGateKey =
  | "pet_policy"
  | "budget_cap"
  | "acoustic_leakage"
  | "laundry_deficiency"
  | "primary_bedroom_dimension";

export interface VetoGateDefinition {
  key: VetoGateKey;
  title: string;
  shortDescription: string;
  fullCriteria: string;
}

export const VETO_GATES: VetoGateDefinition[] = [
  {
    key: "pet_policy",
    title: "Pet Policy & Pet Feasibility",
    shortDescription: "Cat restrictions, excessive fees, or zero dual litter-box space",
    fullCriteria:
      "Building restricts cats, charges exorbitant deposits, or lacks floor-plan space to place two litter boxes away from kitchen prep and dining zones.",
  },
  {
    key: "budget_cap",
    title: "Hard Budget Cap",
    shortDescription: "All-in monthly rent & fees exceed monthly maximum ceiling",
    fullCriteria:
      "All-in monthly cost (base rent, mandatory amenity fees, parking space, and pet rent) exceeds the maximum monthly ceiling.",
  },
  {
    key: "acoustic_leakage",
    title: "Severe Rail / Street Acoustic Leakage",
    shortDescription: "Train horn, track squeal, or street rumble audible in primary bedroom",
    fullCriteria:
      "Unmitigated train horn, track squeal, or commercial truck decibels audible inside the closed primary bedroom.",
  },
  {
    key: "laundry_deficiency",
    title: "Laundry Deficiency",
    shortDescription: "Missing in-unit washer and dryer",
    fullCriteria: "Absence of an in-unit washer and dryer.",
  },
  {
    key: "primary_bedroom_dimension",
    title: "Primary Bedroom Dimension Failure",
    shortDescription: "Cannot fit king bed, 2 nightstands & closet swing clearance",
    fullCriteria:
      "Inability to comfortably fit a king-size bed, two nightstands, and maintain full closet door clearance.",
  },
];

export interface ScoringBreakdown {
  commute: number;       // max 25
  layout: number;        // max 25
  environmental: number; // max 20
  financial: number;     // max 15
  operations: number;    // max 15
  notes?: string;
  vetoTriggered?: boolean;
  vetoReason?: string;
  vetoKeys?: VetoGateKey[];
  updated_at?: string;
}

export type ConsensusTier =
  | "Top Contender"
  | "Solid Backup"
  | "Split Decision"
  | "Archived";

export type DualEvaluationLifecycle =
  | "not_started"
  | "single_completed"
  | "consensus_ready";

export interface DualEvaluation {
  reviewer1: ScoringBreakdown; // Zach
  reviewer2: ScoringBreakdown; // Ima
  status: DualEvaluationLifecycle;
  pendingReviewer?: "Zach" | "Ima";
  compositeScore?: number;
  divergenceDelta?: number;
  tier: ConsensusTier | "Pending Review";
  vetoTriggered?: boolean;
  vetoReason?: string;
  vetoKeys?: VetoGateKey[];
  updated_at?: string;
}

export interface Building {
  slug: string;
  name: string;
  address: string;
  city: BuildingCity;
  station: string;
  line: TransitLine;
  walk_time_minutes: number;
  peak_commute_minutes: number;
  pet_policy: string;
  parking_monthly_fee: number | null;
  amenity_fee_annual: number | null;
  website_url: string;
  scraper_engine: ScraperEngine;
  is_favorite?: boolean;
  is_baseline?: boolean;
  // Google Reviews & Places API integration
  google_rating?: number | null;
  google_review_count?: number | null;
  google_maps_url?: string | null;
  google_place_id?: string | null;
  google_reviews_updated_at?: string | null;
  // Google Routes API commute integration
  commute_230_park_minutes?: number | null;
  commute_saks_minutes?: number | null;
  station_walk_minutes?: number | null;
  station_walk_meters?: number | null;
  commute_updated_at?: string | null;
  // Google Geocoding & Street View integration
  latitude?: number | null;
  longitude?: number | null;
  has_street_view?: boolean;
}

export interface PriceHistoryEntry {
  date: string; // ISO date string (YYYY-MM-DD)
  rent_monthly: number;
  net_effective_rent?: number | null;
  available_date?: string | null;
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
  is_baseline?: boolean;
  direct_url: string;
  first_seen_at?: string | null;
  last_scraped_at?: string | null;
  last_seen_at?: string | null;
  price_history?: PriceHistoryEntry[];
  evaluations?: {
    zach?: ReviewerEvaluation;
    ima?: ReviewerEvaluation;
  };
  dualEvaluation?: DualEvaluation;
}

export type ApartmentUnit = Unit;

export type SortDirection = "asc" | "desc";

export type UnitSortOption =
  | "price"
  | "total_fees"
  | "price_sqft"
  | "google_rating"
  | "sqft"
  | "available_date"
  | "station_walk"
  | "commute_230_park"
  | "commute_saks"
  | "composite"
  | "delta";

export const DEFAULT_MAX_WALK_MINUTES = 25;

export type ViewMode = "list" | "map" | "split";

export interface FilterState {
  cities: WestchesterCity[];
  buildingSlugs: string[];
  line: MetroNorthLine | "ALL";
  maxWalkMinutes: number;
  aprilWindowOnly: boolean;
  mutualShortlistOnly: boolean;
  favoritesOnly: boolean;
  showBaseline: boolean;
  selectedBuildingSlug: string | null;
  sortBy: UnitSortOption;
  sortDirection: SortDirection;
}
