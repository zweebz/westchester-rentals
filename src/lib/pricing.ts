import type {
  Building,
  PriceHistoryEntry,
  SortDirection,
  Unit,
  UnitSortOption,
} from "@/types/database";
import { calculateReviewerTotal } from "@/lib/scoring";

export interface SortOptionConfig {
  label: string;
  value: UnitSortOption;
  defaultDirection: SortDirection;
}

export const SORT_OPTIONS: SortOptionConfig[] = [
  { label: "Price", value: "price", defaultDirection: "asc" },
  { label: "Est. Total w/ Fees", value: "total_fees", defaultDirection: "asc" },
  { label: "Price / Sq Ft", value: "price_sqft", defaultDirection: "asc" },
  { label: "Google Rating", value: "google_rating", defaultDirection: "desc" },
  { label: "Sq Ft", value: "sqft", defaultDirection: "desc" },
  { label: "Available Date", value: "available_date", defaultDirection: "asc" },
  { label: "Station Walk", value: "station_walk", defaultDirection: "asc" },
  { label: "230 Park Commute", value: "commute_230_park", defaultDirection: "asc" },
  { label: "Saks 5th Ave Commute", value: "commute_saks", defaultDirection: "asc" },
  { label: "Scorecard Composite", value: "composite", defaultDirection: "desc" },
  { label: "Scorecard Divergence (Δ)", value: "delta", defaultDirection: "asc" },
];

export function getDefaultSortDirection(sortBy: UnitSortOption): SortDirection {
  return SORT_OPTIONS.find((opt) => opt.value === sortBy)?.defaultDirection ?? "asc";
}

/**
 * Calculate price per square foot: grossRent / sqft (formatted to 2 decimal places).
 * Returns null if rent or sqft is missing, NaN, or <= 0.
 */
export function calculatePricePerSqFt(
  grossRent: number | null | undefined,
  sqft: number | null | undefined
): number | null {
  if (
    grossRent == null ||
    isNaN(grossRent) ||
    grossRent <= 0 ||
    sqft == null ||
    isNaN(sqft) ||
    sqft <= 0
  ) {
    return null;
  }
  return Number((grossRent / sqft).toFixed(2));
}

/**
 * Calculate estimated total monthly cost with fees:
 * grossRent + parking_monthly_fee + (amenity_fee_annual / 12)
 * Returns null if grossRent is missing, NaN, or <= 0.
 */
export function calculateEstTotalWithFees(
  grossRent: number | null | undefined,
  parkingMonthlyFee: number | null | undefined,
  amenityFeeAnnual: number | null | undefined
): number | null {
  if (grossRent == null || isNaN(grossRent) || grossRent <= 0) {
    return null;
  }
  const parking =
    parkingMonthlyFee != null && !isNaN(parkingMonthlyFee) && parkingMonthlyFee > 0
      ? parkingMonthlyFee
      : 0;
  const amenityMonthly =
    amenityFeeAnnual != null && !isNaN(amenityFeeAnnual) && amenityFeeAnnual > 0
      ? amenityFeeAnnual / 12
      : 0;
  return Number((grossRent + parking + amenityMonthly).toFixed(2));
}

/**
 * Resolve effective gross rent from a unit (gross_rent ?? rent_monthly).
 */
export function getUnitGrossRent(unit: Unit): number | null {
  const rent = unit.gross_rent ?? unit.rent_monthly;
  if (rent == null || isNaN(rent) || rent <= 0) return null;
  return rent;
}

/**
 * Resolve price per sqft for a unit record.
 */
export function getUnitPricePerSqFt(unit: Unit): number | null {
  const grossRent = getUnitGrossRent(unit);
  return calculatePricePerSqFt(grossRent, unit.sqft);
}

/**
 * Resolve estimated total monthly cost with building fees for a unit.
 */
export function getUnitEstTotalWithFees(
  unit: Unit,
  building?: Building | null
): number | null {
  const grossRent = getUnitGrossRent(unit);
  return calculateEstTotalWithFees(
    grossRent,
    building?.parking_monthly_fee,
    building?.amenity_fee_annual
  );
}

/**
 * Format price per sq ft as `$X.XX / sq ft`.
 */
export function formatPricePerSqFt(value: number | null | undefined): string | null {
  if (value == null || isNaN(value)) return null;
  return `$${value.toFixed(2)} / sq ft`;
}

/**
 * Helper to retrieve a single reviewer's score from a unit's dualEvaluation.
 */
function getSingleCompletedScore(unit: Unit): number | null {
  const evalData = unit.dualEvaluation;
  if (!evalData) return null;
  const s1 = calculateReviewerTotal(evalData.reviewer1);
  const s2 = calculateReviewerTotal(evalData.reviewer2);
  if (s1 > 0) return s1;
  if (s2 > 0) return s2;
  return null;
}

/**
 * Parse a nullable ISO/date string to epoch milliseconds for chronological sorting.
 */
function parseAvailableTimestamp(rawDate: string | null | undefined): number | null {
  if (!rawDate || typeof rawDate !== "string") return null;
  const trimmed = rawDate.trim();
  if (!trimmed) return null;
  const parsed = Date.parse(trimmed);
  return Number.isNaN(parsed) ? null : parsed;
}

/**
 * Helper to return finite numeric value or null.
 */
function toFiniteNumber(val: number | null | undefined): number | null {
  return typeof val === "number" && !Number.isNaN(val) ? val : null;
}

/**
 * Sort units by the selected `UnitSortOption` and `SortDirection`.
 * Null/missing values always sort to the bottom regardless of ascending or descending order.
 */
export function sortUnits(
  units: Unit[],
  sortBy: UnitSortOption,
  buildingMap: Map<string, Building>,
  sortDirection: SortDirection = getDefaultSortDirection(sortBy)
): Unit[] {
  const isAscending = sortDirection === "asc";

  return [...units].sort((a, b) => {
    // 1. Scorecard sorting: Composite Score
    if (sortBy === "composite") {
      const aVetoed = Boolean(a.dualEvaluation?.vetoTriggered);
      const bVetoed = Boolean(b.dualEvaluation?.vetoTriggered);

      // Vetoed units sort strictly to the bottom
      if (aVetoed && !bVetoed) return 1;
      if (!aVetoed && bVetoed) return -1;
      if (aVetoed && bVetoed) return a.id.localeCompare(b.id);

      const aReady = a.dualEvaluation?.status === "consensus_ready" && a.dualEvaluation.compositeScore != null;
      const bReady = b.dualEvaluation?.status === "consensus_ready" && b.dualEvaluation.compositeScore != null;

      // Rank 1: Consensus ready
      if (aReady && bReady) {
        const compA = a.dualEvaluation!.compositeScore!;
        const compB = b.dualEvaluation!.compositeScore!;
        if (compA !== compB) return isAscending ? compA - compB : compB - compA;
        // Secondary: lower divergence delta
        const deltaA = a.dualEvaluation!.divergenceDelta ?? 0;
        const deltaB = b.dualEvaluation!.divergenceDelta ?? 0;
        if (deltaA !== deltaB) return deltaA - deltaB;
        // Tertiary: lowest rent
        const rentA = getUnitGrossRent(a) ?? Infinity;
        const rentB = getUnitGrossRent(b) ?? Infinity;
        if (rentA !== rentB) return rentA - rentB;
        return a.id.localeCompare(b.id);
      }
      if (aReady && !bReady) return -1;
      if (!aReady && bReady) return 1;

      // Rank 2: Single completed
      const aSingle = a.dualEvaluation?.status === "single_completed";
      const bSingle = b.dualEvaluation?.status === "single_completed";
      if (aSingle && bSingle) {
        const scoreA = getSingleCompletedScore(a) ?? 0;
        const scoreB = getSingleCompletedScore(b) ?? 0;
        if (scoreA !== scoreB) return isAscending ? scoreA - scoreB : scoreB - scoreA;
        const rentA = getUnitGrossRent(a) ?? Infinity;
        const rentB = getUnitGrossRent(b) ?? Infinity;
        if (rentA !== rentB) return rentA - rentB;
        return a.id.localeCompare(b.id);
      }
      if (aSingle && !bSingle) return -1;
      if (!aSingle && bSingle) return 1;

      // Rank 3: Unscored units ordered by lowest rent
      const rentA = getUnitGrossRent(a) ?? Infinity;
      const rentB = getUnitGrossRent(b) ?? Infinity;
      if (rentA !== rentB) return rentA - rentB;
      return a.id.localeCompare(b.id);
    }

    // 2. Scorecard sorting: Divergence (Delta)
    if (sortBy === "delta") {
      const aReady =
        !a.dualEvaluation?.vetoTriggered &&
        a.dualEvaluation?.status === "consensus_ready" &&
        a.dualEvaluation.divergenceDelta != null;
      const bReady =
        !b.dualEvaluation?.vetoTriggered &&
        b.dualEvaluation?.status === "consensus_ready" &&
        b.dualEvaluation.divergenceDelta != null;

      // Rank 1: Completed consensus evaluations
      if (aReady && bReady) {
        const deltaA = a.dualEvaluation!.divergenceDelta!;
        const deltaB = b.dualEvaluation!.divergenceDelta!;
        if (deltaA !== deltaB) return isAscending ? deltaA - deltaB : deltaB - deltaA;
        // Secondary tie-break: highest composite score
        const compA = a.dualEvaluation!.compositeScore ?? 0;
        const compB = b.dualEvaluation!.compositeScore ?? 0;
        if (compA !== compB) return compB - compA;
        // Tertiary tie-break: lowest rent
        const rentA = getUnitGrossRent(a) ?? Infinity;
        const rentB = getUnitGrossRent(b) ?? Infinity;
        if (rentA !== rentB) return rentA - rentB;
        return a.id.localeCompare(b.id);
      }

      // Rank 2: Single-scored, unscored, or vetoed units sort to bottom
      if (aReady && !bReady) return -1;
      if (!aReady && bReady) return 1;

      const rentA = getUnitGrossRent(a) ?? Infinity;
      const rentB = getUnitGrossRent(b) ?? Infinity;
      if (rentA !== rentB) return rentA - rentB;
      return a.id.localeCompare(b.id);
    }

    const bldA = buildingMap.get(a.building_slug);
    const bldB = buildingMap.get(b.building_slug);

    let valA: number | null = null;
    let valB: number | null = null;

    switch (sortBy) {
      case "price": {
        valA = getUnitGrossRent(a);
        valB = getUnitGrossRent(b);
        break;
      }
      case "total_fees": {
        valA = getUnitEstTotalWithFees(a, bldA);
        valB = getUnitEstTotalWithFees(b, bldB);
        break;
      }
      case "price_sqft": {
        valA = getUnitPricePerSqFt(a);
        valB = getUnitPricePerSqFt(b);
        break;
      }
      case "google_rating": {
        valA = toFiniteNumber(bldA?.google_rating);
        valB = toFiniteNumber(bldB?.google_rating);
        break;
      }
      case "sqft": {
        valA = a.sqft != null && !isNaN(a.sqft) && a.sqft > 0 ? a.sqft : null;
        valB = b.sqft != null && !isNaN(b.sqft) && b.sqft > 0 ? b.sqft : null;
        break;
      }
      case "available_date": {
        valA = parseAvailableTimestamp(a.available_date);
        valB = parseAvailableTimestamp(b.available_date);
        break;
      }
      case "station_walk": {
        valA = toFiniteNumber(bldA?.station_walk_minutes ?? bldA?.walk_time_minutes);
        valB = toFiniteNumber(bldB?.station_walk_minutes ?? bldB?.walk_time_minutes);
        break;
      }
      case "commute_230_park": {
        valA = toFiniteNumber(bldA?.commute_230_park_minutes);
        valB = toFiniteNumber(bldB?.commute_230_park_minutes);
        break;
      }
      case "commute_saks": {
        valA = toFiniteNumber(bldA?.commute_saks_minutes);
        valB = toFiniteNumber(bldB?.commute_saks_minutes);
        break;
      }
    }

    // Null values always sort to the bottom regardless of ascending/descending order
    if (valA === null && valB === null) return a.id.localeCompare(b.id);
    if (valA === null) return 1;
    if (valB === null) return -1;

    if (valA !== valB) {
      return isAscending ? valA - valB : valB - valA;
    }

    // Secondary tie-breaker for Google Rating: higher review count first
    if (sortBy === "google_rating") {
      const revA = toFiniteNumber(bldA?.google_review_count);
      const revB = toFiniteNumber(bldB?.google_review_count);
      if (revA !== null && revB !== null && revA !== revB) {
        return revB - revA;
      }
      if (revA !== null && revB === null) return -1;
      if (revA === null && revB !== null) return 1;
    }

    // Secondary tie-breaker for Sq Ft (and general numeric ties): lowest gross rent
    if (sortBy === "sqft" || sortBy === "google_rating" || sortBy === "station_walk" || sortBy === "commute_230_park" || sortBy === "commute_saks") {
      const rentA = getUnitGrossRent(a);
      const rentB = getUnitGrossRent(b);
      if (rentA !== null && rentB !== null && rentA !== rentB) {
        return rentA - rentB;
      }
      if (rentA !== null && rentB === null) return -1;
      if (rentA === null && rentB !== null) return 1;
    }

    return a.id.localeCompare(b.id);
  });
}

export interface PriceTrendSummary {
  entries: PriceHistoryEntry[];
  initialRent: number;
  currentRent: number;
  totalDelta: number;
  percentChange: number;
  lastDelta: number;
  daysOnMarket: number | null;
  availabilityChanged: boolean;
}

function parseTimestampMs(rawDate: string | null | undefined): number | null {
  if (!rawDate || typeof rawDate !== "string") return null;
  const trimmed = rawDate.trim();
  if (!trimmed) return null;
  const ms = Date.parse(trimmed);
  return Number.isFinite(ms) ? ms : null;
}

/**
 * Normalize a unit's `price_history` chronologically and compute trend metrics
 * and days-on-market without mutating the source array.
 */
export function getPriceHistorySummary(
  unit: Unit,
  now: Date = new Date()
): PriceTrendSummary | null {
  const rawEntries = Array.isArray(unit.price_history) ? unit.price_history : [];
  const entries = rawEntries
    .filter(
      (entry): entry is PriceHistoryEntry =>
        Boolean(entry) &&
        typeof entry.date === "string" &&
        entry.date.trim().length > 0 &&
        typeof entry.rent_monthly === "number" &&
        Number.isFinite(entry.rent_monthly) &&
        entry.rent_monthly > 0 &&
        parseTimestampMs(entry.date) !== null
    )
    .map((entry) => ({
      date: entry.date.trim(),
      rent_monthly: entry.rent_monthly,
      net_effective_rent:
        typeof entry.net_effective_rent === "number" &&
        Number.isFinite(entry.net_effective_rent)
          ? entry.net_effective_rent
          : null,
      available_date:
        typeof entry.available_date === "string" && entry.available_date.trim()
          ? entry.available_date.trim()
          : null,
    }))
    .sort((a, b) => a.date.localeCompare(b.date));

  const firstSeenMs =
    parseTimestampMs(unit.first_seen_at) ??
    (entries.length > 0 ? parseTimestampMs(entries[0].date) : null);

  const daysOnMarket =
    firstSeenMs !== null
      ? Math.max(0, Math.floor((now.getTime() - firstSeenMs) / (1000 * 60 * 60 * 24)))
      : null;

  if (entries.length === 0 && daysOnMarket === null) {
    return null;
  }

  const fallbackRent = getUnitGrossRent(unit) ?? 0;
  const initialRent = entries.length > 0 ? entries[0].rent_monthly : fallbackRent;
  const currentRent =
    entries.length > 0 ? entries[entries.length - 1].rent_monthly : fallbackRent;
  const totalDelta = Number((currentRent - initialRent).toFixed(2));
  const percentChange =
    initialRent > 0 ? Number(((totalDelta / initialRent) * 100).toFixed(1)) : 0;
  const lastDelta =
    entries.length >= 2
      ? Number(
          (
            entries[entries.length - 1].rent_monthly -
            entries[entries.length - 2].rent_monthly
          ).toFixed(2)
        )
      : 0;

  const distinctAvailDates = new Set(
    entries
      .map((entry) => entry.available_date)
      .filter((d): d is string => Boolean(d))
  );

  return {
    entries,
    initialRent,
    currentRent,
    totalDelta,
    percentChange,
    lastDelta,
    daysOnMarket,
    availabilityChanged: distinctAvailDates.size > 1,
  };
}

export interface BaselineComparison {
  /** Monthly all-in delta: unitTotalWithFees - baselineTotalWithFees */
  rentDelta: number | null;
  /** Base gross rent delta: unitGrossRent - baselineGrossRent */
  grossRentDelta: number | null;
  /** Square footage delta: unit.sqft - baselineUnit.sqft */
  sqftDelta: number | null;
  /** Percentage space gain/loss relative to baseline sqft (rounded integer, e.g. 79 for +79%) */
  sqftPctGain: number | null;
  /** Price per sq ft delta: unitPricePerSqFt - baselinePricePerSqFt */
  ppsfDelta: number | null;
  /** Commute delta to 230 Park Ave in minutes (unit building - baseline building) */
  commute230ParkDelta: number | null;
  /** Commute delta to Saks Fifth Ave in minutes (unit building - baseline building) */
  commuteSaksDelta: number | null;
}

/**
 * Compute exact comparison deltas for a candidate apartment against the pinned
 * baseline home (Shanti Tower Unit 3F: 660 sq ft, $3,451.26/mo, $5.23/sq ft).
 */
export function compareToBaseline(
  unit: Unit,
  building: Building | null | undefined,
  baselineUnit: Unit | null | undefined,
  baselineBuilding: Building | null | undefined
): BaselineComparison | null {
  if (!baselineUnit || unit.is_baseline) {
    return null;
  }

  const unitTotalWithFees = getUnitEstTotalWithFees(unit, building);
  const baselineTotalWithFees = getUnitEstTotalWithFees(
    baselineUnit,
    baselineBuilding
  );
  const rentDelta =
    unitTotalWithFees != null && baselineTotalWithFees != null
      ? Number((unitTotalWithFees - baselineTotalWithFees).toFixed(2))
      : null;

  const unitGrossRent = getUnitGrossRent(unit);
  const baselineGrossRent = getUnitGrossRent(baselineUnit);
  const grossRentDelta =
    unitGrossRent != null && baselineGrossRent != null
      ? Number((unitGrossRent - baselineGrossRent).toFixed(2))
      : null;

  const unitSqft =
    unit.sqft != null && !isNaN(unit.sqft) && unit.sqft > 0 ? unit.sqft : null;
  const baselineSqft =
    baselineUnit.sqft != null &&
    !isNaN(baselineUnit.sqft) &&
    baselineUnit.sqft > 0
      ? baselineUnit.sqft
      : null;

  const sqftDelta =
    unitSqft != null && baselineSqft != null ? unitSqft - baselineSqft : null;
  const sqftPctGain =
    sqftDelta != null && baselineSqft != null
      ? Math.round((sqftDelta / baselineSqft) * 100)
      : null;

  const unitPpsf = getUnitPricePerSqFt(unit);
  const baselinePpsf = getUnitPricePerSqFt(baselineUnit);
  const ppsfDelta =
    unitPpsf != null && baselinePpsf != null
      ? Number((unitPpsf - baselinePpsf).toFixed(2))
      : null;

  const unit230 = toFiniteNumber(building?.commute_230_park_minutes);
  const base230 = toFiniteNumber(baselineBuilding?.commute_230_park_minutes);
  const commute230ParkDelta =
    unit230 != null && base230 != null ? unit230 - base230 : null;

  const unitSaks = toFiniteNumber(building?.commute_saks_minutes);
  const baseSaks = toFiniteNumber(baselineBuilding?.commute_saks_minutes);
  const commuteSaksDelta =
    unitSaks != null && baseSaks != null ? unitSaks - baseSaks : null;

  return {
    rentDelta,
    grossRentDelta,
    sqftDelta,
    sqftPctGain,
    ppsfDelta,
    commute230ParkDelta,
    commuteSaksDelta,
  };
}

