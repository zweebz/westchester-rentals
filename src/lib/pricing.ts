import type { Building, Unit, UnitSortOption } from "@/types/database";
import { calculateReviewerTotal } from "@/lib/scoring";

export const SORT_OPTIONS: { label: string; value: UnitSortOption }[] = [
  { label: "Scorecard: Highest Composite", value: "composite_desc" },
  { label: "Scorecard: Lowest Divergence (Δ)", value: "delta_asc" },
  { label: "Gross Rent: Low to High", value: "rent_asc" },
  { label: "Gross Rent: High to Low", value: "rent_desc" },
  { label: "Est Total w/ Fees: Low to High", value: "total_fees_asc" },
  { label: "Est Total w/ Fees: High to Low", value: "total_fees_desc" },
  { label: "Price / Sq Ft: Low to High", value: "price_sqft_asc" },
  { label: "Price / Sq Ft: High to Low", value: "price_sqft_desc" },
  { label: "Sq Ft: High to Low", value: "sqft_desc" },
  { label: "Sq Ft: Low to High", value: "sqft_asc" },
];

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
 * Sort units by the selected `UnitSortOption`.
 * Null values (e.g., "Call for Pricing" or missing sqft) always sort to the bottom
 * regardless of ascending or descending order.
 */
export function sortUnits(
  units: Unit[],
  sortBy: UnitSortOption,
  buildingMap: Map<string, Building>
): Unit[] {
  return [...units].sort((a, b) => {
    // 1. Scorecard sorting: Highest Composite
    if (sortBy === "composite_desc") {
      const aVetoed = Boolean(a.dualEvaluation?.vetoTriggered);
      const bVetoed = Boolean(b.dualEvaluation?.vetoTriggered);

      // Rank 4: Vetoed units sort strictly to the bottom
      if (aVetoed && !bVetoed) return 1;
      if (!aVetoed && bVetoed) return -1;
      if (aVetoed && bVetoed) return a.id.localeCompare(b.id);

      const aReady = a.dualEvaluation?.status === "consensus_ready" && a.dualEvaluation.compositeScore != null;
      const bReady = b.dualEvaluation?.status === "consensus_ready" && b.dualEvaluation.compositeScore != null;

      // Rank 1: Consensus ready
      if (aReady && bReady) {
        const compA = a.dualEvaluation!.compositeScore!;
        const compB = b.dualEvaluation!.compositeScore!;
        if (compA !== compB) return compB - compA; // Descending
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
        if (scoreA !== scoreB) return scoreB - scoreA;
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

    // 2. Scorecard sorting: Lowest Divergence (Delta)
    if (sortBy === "delta_asc") {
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
        if (deltaA !== deltaB) return deltaA - deltaB; // Ascending delta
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

    let valA: number | null = null;
    let valB: number | null = null;
    let isAscending = true;

    switch (sortBy) {
      case "rent_asc":
      case "rent_desc": {
        valA = getUnitGrossRent(a);
        valB = getUnitGrossRent(b);
        isAscending = sortBy === "rent_asc";
        break;
      }
      case "total_fees_asc":
      case "total_fees_desc": {
        const bldA = buildingMap.get(a.building_slug);
        const bldB = buildingMap.get(b.building_slug);
        valA = getUnitEstTotalWithFees(a, bldA);
        valB = getUnitEstTotalWithFees(b, bldB);
        isAscending = sortBy === "total_fees_asc";
        break;
      }
      case "price_sqft_asc":
      case "price_sqft_desc": {
        valA = getUnitPricePerSqFt(a);
        valB = getUnitPricePerSqFt(b);
        isAscending = sortBy === "price_sqft_asc";
        break;
      }
      case "sqft_desc":
      case "sqft_asc": {
        valA = a.sqft != null && !isNaN(a.sqft) && a.sqft > 0 ? a.sqft : null;
        valB = b.sqft != null && !isNaN(b.sqft) && b.sqft > 0 ? b.sqft : null;
        isAscending = sortBy === "sqft_asc";
        break;
      }
    }

    // Null values always sort to the bottom regardless of order
    if (valA === null && valB === null) return a.id.localeCompare(b.id);
    if (valA === null) return 1;
    if (valB === null) return -1;

    if (valA !== valB) {
      return isAscending ? valA - valB : valB - valA;
    }

    // When tied on square footage in sqft_desc / sqft_asc, use lowest gross rent as secondary tie-breaker
    if (sortBy === "sqft_desc" || sortBy === "sqft_asc") {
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

