import { doc, setDoc } from "firebase/firestore";
import { db } from "@/lib/firebase";
import type {
  ConsensusTier,
  DualEvaluation,
  DualEvaluationLifecycle,
  ScoringBreakdown,
  VetoGateKey,
} from "@/types/database";

export const SCORING_MAX_POINTS = {
  commute: 25,
  layout: 25,
  environmental: 20,
  financial: 15,
  operations: 15,
} as const;

export type PillarKey = keyof typeof SCORING_MAX_POINTS;

export interface PillarSubCriteria {
  label: string;
  points: number;
  description: string;
}

export interface PillarDefinition {
  key: PillarKey;
  name: string;
  weight: number;
  iconName: string;
  description: string;
  subCriteria: PillarSubCriteria[];
}

export const PILLARS: PillarDefinition[] = [
  {
    key: "commute",
    name: "Transit & Commute Friction",
    weight: 25,
    iconName: "TrainFront",
    description: "Walking distance to Metro-North, peak express time to GCT, and corridor safety.",
    subCriteria: [
      {
        label: "Station Walk Time",
        points: 10,
        description: "10 pts: ≤5 min walk; 7 pts: 6-10 min; 4 pts: 11-15 min; 0 pts: >15 min or requires bus.",
      },
      {
        label: "Train Frequency & Peak Commute",
        points: 8,
        description: "Direct access to express trains to Grand Central in ≤35m, min 2 trains/hour off-peak.",
      },
      {
        label: "Pedestrian Corridor Quality",
        points: 4,
        description: "Direct, well-lit sidewalks and active streetscapes between building entrance and platform.",
      },
      {
        label: "Parking Structure Access",
        points: 3,
        description: "Direct elevator access from garage to residence floor, reserved stalls, guest parking.",
      },
    ],
  },
  {
    key: "layout",
    name: "Usable Layout & Storage Ergonomics",
    weight: 25,
    iconName: "Maximize2",
    description: "Office utility in 2nd bedroom, prep counter space, living room width, and closet capacity.",
    subCriteria: [
      {
        label: "Secondary Bedroom Utility",
        points: 9,
        description: "Rectangular footprint capable of dual-desk home office + guest room without bottlenecking.",
      },
      {
        label: "Storage & Closet Capacity",
        points: 6,
        description: "Walk-in primary closet, coat closet at entry, linen shelving, and basement storage cage.",
      },
      {
        label: "Kitchen Flow & Cooking Prep",
        points: 6,
        description: "Min 6 continuous feet of prep counter, vented hood, full dishwasher, fridge clearance.",
      },
      {
        label: "Living Room Geometry",
        points: 4,
        description: "Min 11-foot wall width accommodating sectional sofa, media console, and natural walkways.",
      },
    ],
  },
  {
    key: "environmental",
    name: "In-Unit Environmental Quality & Noise",
    weight: 20,
    iconName: "VolumeX",
    description: "Concrete slab soundproofing, central HVAC vs PTAC, natural daylight, and corridor seal.",
    subCriteria: [
      {
        label: "Acoustic Isolation",
        points: 8,
        description: "Concrete slab construction between floors, heavy solid-core entry doors, double/triple glazing.",
      },
      {
        label: "HVAC Architecture",
        points: 5,
        description: "Central ducted multi-zone heat pump (5 pts) vs perimeter loud through-wall PTAC units (1 pt).",
      },
      {
        label: "Daylight & Window Orientation",
        points: 4,
        description: "South or West exposure with open sky view (4 pts) vs shadowed inner courtyards/North (1 pt).",
      },
      {
        label: "Airflow & Odor Barrier",
        points: 3,
        description: "Strong bathroom exhaust, operable casement windows with clean screens, zero hallway cooking odors.",
      },
    ],
  },
  {
    key: "financial",
    name: "Total Financial Reality & Net Value",
    weight: 15,
    iconName: "DollarSign",
    description: "Net effective rent vs target budget, transparent add-on fees, and concession structures.",
    subCriteria: [
      {
        label: "Net Effective vs Target Budget",
        points: 7,
        description: "Base rent plus amortized concessions falling safely within monthly spending boundaries.",
      },
      {
        label: "Ancillary Fee Overhead",
        points: 5,
        description: "Transparent, capped add-ons: parking ≤$200/mo, pet rent ≤$75/mo, amenity fee ≤$750/yr.",
      },
      {
        label: "Concession & Lease Terms",
        points: 3,
        description: "Look-and-lease amortized credit options, flexible 13-15 mo terms, fair renewal history.",
      },
    ],
  },
  {
    key: "operations",
    name: "Building Operations & Everyday Amenities",
    weight: 15,
    iconName: "Cat",
    description: "Cat window perches and utility space, package delivery lockers, rapid elevators, gym.",
    subCriteria: [
      {
        label: "Pet Comfort & Layout Suitability",
        points: 5,
        description: "Wide window sills for cat perching, pet-friendly staff, dedicated floor utility space for litter/feeding.",
      },
      {
        label: "Package & Cold Storage Management",
        points: 4,
        description: "Secured package room with 24/7 keycard access, cold storage lockers for grocery deliveries.",
      },
      {
        label: "Vertical Transit & Elevator Ratio",
        points: 3,
        description: "At least two rapid passenger elevators plus a dedicated freight elevator to eliminate move-in bottlenecks.",
      },
      {
        label: "Practical Resident Amenities",
        points: 3,
        description: "Well-maintained gym with free weights & cardio, secure bike storage room, functional co-working space.",
      },
    ],
  },
];

export function createEmptyScoringBreakdown(): ScoringBreakdown {
  return {
    commute: 0,
    layout: 0,
    environmental: 0,
    financial: 0,
    operations: 0,
    notes: "",
    vetoTriggered: false,
    vetoKeys: [],
    vetoReason: "",
  };
}

/**
 * Calculate the total score for a reviewer's breakdown (0-100 pts).
 */
export function calculateReviewerTotal(
  breakdown: Partial<ScoringBreakdown> | undefined | null
): number {
  if (!breakdown) return 0;
  const commute = Math.min(SCORING_MAX_POINTS.commute, Math.max(0, breakdown.commute ?? 0));
  const layout = Math.min(SCORING_MAX_POINTS.layout, Math.max(0, breakdown.layout ?? 0));
  const environmental = Math.min(SCORING_MAX_POINTS.environmental, Math.max(0, breakdown.environmental ?? 0));
  const financial = Math.min(SCORING_MAX_POINTS.financial, Math.max(0, breakdown.financial ?? 0));
  const operations = Math.min(SCORING_MAX_POINTS.operations, Math.max(0, breakdown.operations ?? 0));
  return commute + layout + environmental + financial + operations;
}

/**
 * Check whether a reviewer breakdown has been submitted/completed.
 */
export function isBreakdownCompleted(
  breakdown: Partial<ScoringBreakdown> | undefined | null
): boolean {
  if (!breakdown) return false;
  if (breakdown.vetoTriggered) return true;
  if (breakdown.updated_at) return true;
  const total = calculateReviewerTotal(breakdown);
  return total > 0;
}

/**
 * Determine the consensus tier from composite score, divergence delta, and veto state.
 */
export function determineConsensusTier(
  compositeScore: number,
  divergenceDelta: number,
  vetoTriggered: boolean = false
): ConsensusTier {
  if (vetoTriggered) {
    return "Archived";
  }
  if (compositeScore >= 85 && divergenceDelta <= 8) {
    return "Top Contender";
  }
  if (compositeScore >= 75 && compositeScore < 85 && divergenceDelta <= 8) {
    return "Solid Backup";
  }
  if (compositeScore >= 75 && divergenceDelta > 8) {
    return "Split Decision";
  }
  return "Archived";
}

/**
 * Synthesizes ratings from Zach (reviewer1) and Ima (reviewer2) into a complete DualEvaluation.
 */
export function computeDualEvaluation(
  reviewer1: ScoringBreakdown | undefined | null,
  reviewer2: ScoringBreakdown | undefined | null
): DualEvaluation {
  const rev1 = reviewer1 ?? createEmptyScoringBreakdown();
  const rev2 = reviewer2 ?? createEmptyScoringBreakdown();

  const rev1Done = isBreakdownCompleted(rev1);
  const rev2Done = isBreakdownCompleted(rev2);

  // Check if either partner triggered a veto
  const vetoTriggered = Boolean(rev1.vetoTriggered || rev2.vetoTriggered);
  const allVetoKeys = Array.from(
    new Set([...(rev1.vetoKeys ?? []), ...(rev2.vetoKeys ?? [])])
  ) as VetoGateKey[];
  const vetoReason =
    [rev1.vetoReason, rev2.vetoReason].filter(Boolean).join("; ") || undefined;

  let status: DualEvaluationLifecycle = "not_started";
  let pendingReviewer: "Zach" | "Ima" | undefined = undefined;
  let compositeScore: number | undefined = undefined;
  let divergenceDelta: number | undefined = undefined;
  let tier: ConsensusTier | "Pending Review" = "Pending Review";

  if (vetoTriggered) {
    status = rev1Done && rev2Done ? "consensus_ready" : "single_completed";
    tier = "Archived";
  } else if (rev1Done && rev2Done) {
    status = "consensus_ready";
    const score1 = calculateReviewerTotal(rev1);
    const score2 = calculateReviewerTotal(rev2);
    compositeScore = Number(((score1 + score2) / 2).toFixed(1));
    divergenceDelta = Number(Math.abs(score1 - score2).toFixed(1));
    tier = determineConsensusTier(compositeScore, divergenceDelta, false);
  } else if (rev1Done || rev2Done) {
    status = "single_completed";
    pendingReviewer = rev1Done ? "Ima" : "Zach";
    tier = "Pending Review";
  } else {
    status = "not_started";
    tier = "Pending Review";
  }

  return {
    reviewer1: rev1,
    reviewer2: rev2,
    status,
    pendingReviewer,
    compositeScore,
    divergenceDelta,
    tier,
    vetoTriggered,
    vetoReason,
    vetoKeys: allVetoKeys,
    updated_at: new Date().toISOString(),
  };
}

const LOCAL_STORAGE_PREFIX = "westchester_eval_";

/**
 * Load offline evaluation from localStorage.
 */
export function getOfflineEvaluation(unitId: string): DualEvaluation | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(`${LOCAL_STORAGE_PREFIX}${unitId}`);
    if (!raw) return null;
    return JSON.parse(raw) as DualEvaluation;
  } catch {
    return null;
  }
}

/**
 * Save evaluation to both localStorage and Firestore (if available).
 */
export async function persistDualEvaluation(
  unitId: string,
  evaluation: DualEvaluation
): Promise<void> {
  // 1. Instant local persistence (offline guarantee for tour walk-throughs)
  if (typeof window !== "undefined") {
    try {
      localStorage.setItem(
        `${LOCAL_STORAGE_PREFIX}${unitId}`,
        JSON.stringify(evaluation)
      );
    } catch (err) {
      console.warn("Failed to cache evaluation in localStorage:", err);
    }
  }

  // 2. Cloud Firestore persistence
  if (db) {
    try {
      const docRef = doc(db, "units", unitId);
      await setDoc(
        docRef,
        {
          dualEvaluation: evaluation,
          last_reviewed_at: new Date().toISOString(),
        },
        { merge: true }
      );
    } catch (err) {
      console.warn("Firestore setDoc failed (working in offline mode):", err);
    }
  }
}

