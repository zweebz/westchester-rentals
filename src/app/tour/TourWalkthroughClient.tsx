"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { doc, getDoc } from "firebase/firestore";
import {
  AlertTriangle,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  Footprints,
  Maximize2,
  Save,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  TrainFront,
  UserCheck,
} from "lucide-react";
import { useAuth } from "@/components/AuthGate";
import { SEED_BUILDINGS, SEED_UNITS } from "@/data/seed-buildings";
import { getMunicipalityTheme } from "@/lib/colors";
import { db } from "@/lib/firebase";
import {
  calculateReviewerTotal,
  computeDualEvaluation,
  createEmptyScoringBreakdown,
  getOfflineEvaluation,
  persistDualEvaluation,
  PILLARS,
  type PillarKey,
} from "@/lib/scoring";
import {
  VETO_GATES,
  type Building,
  type DualEvaluation,
  type ReviewerKey,
  type ScoringBreakdown,
  type Unit,
  type VetoGateKey,
} from "@/types/database";

interface TourWalkthroughClientProps {
  unitId: string;
}

export function TourWalkthroughClient({ unitId }: TourWalkthroughClientProps) {
  const { reviewerKey } = useAuth();
  const [unit, setUnit] = useState<Unit | null>(() => {
    return SEED_UNITS.find((u) => u.id === unitId) ?? null;
  });
  const [building, setBuilding] = useState<Building | null>(null);
  const [activeReviewer, setActiveReviewer] = useState<ReviewerKey>(reviewerKey);
  const [saveStatus, setSaveStatus] = useState<"idle" | "saving" | "saved">("idle");
  const [expandedPillar, setExpandedPillar] = useState<PillarKey | null>(null);

  // Reviewer scoring breakdowns
  const [rev1Breakdown, setRev1Breakdown] = useState<ScoringBreakdown>(() => {
    const seed = SEED_UNITS.find((u) => u.id === unitId);
    return seed?.dualEvaluation?.reviewer1 ?? createEmptyScoringBreakdown();
  });

  const [rev2Breakdown, setRev2Breakdown] = useState<ScoringBreakdown>(() => {
    const seed = SEED_UNITS.find((u) => u.id === unitId);
    return seed?.dualEvaluation?.reviewer2 ?? createEmptyScoringBreakdown();
  });

  // Load from offline storage or Firestore on mount
  useEffect(() => {
    let cancelled = false;

    // Check offline localStorage first
    const offline = getOfflineEvaluation(unitId);
    if (offline) {
      if (offline.reviewer1) setRev1Breakdown(offline.reviewer1);
      if (offline.reviewer2) setRev2Breakdown(offline.reviewer2);
    }

    // Try fetching live Firestore doc
    async function loadUnitFromFirestore() {
      if (!db) return;
      try {
        const snap = await getDoc(doc(db, "units", unitId));
        if (cancelled) return;
        if (snap.exists()) {
          const remoteUnit = { ...(snap.data() as Unit), id: snap.id };
          setUnit(remoteUnit);
          if (remoteUnit.dualEvaluation) {
            if (!offline) {
              setRev1Breakdown(remoteUnit.dualEvaluation.reviewer1 ?? createEmptyScoringBreakdown());
              setRev2Breakdown(remoteUnit.dualEvaluation.reviewer2 ?? createEmptyScoringBreakdown());
            }
          }
        }
      } catch (err) {
        console.warn("Could not load unit from Firestore, using offline/seed:", err);
      }
    }

    loadUnitFromFirestore();

    return () => {
      cancelled = true;
    };
  }, [unitId]);

  // Match building
  useEffect(() => {
    if (!unit) return;
    const b = SEED_BUILDINGS.find((bld) => bld.slug === unit.building_slug);
    if (b) setBuilding(b);
  }, [unit]);

  // Dynamic consensus evaluation
  const liveDualEvaluation: DualEvaluation = useMemo(() => {
    return computeDualEvaluation(rev1Breakdown, rev2Breakdown);
  }, [rev1Breakdown, rev2Breakdown]);

  // Active breakdown for current reviewer tab
  const activeBreakdown = activeReviewer === "zach" ? rev1Breakdown : rev2Breakdown;
  const setActiveBreakdown = activeReviewer === "zach" ? setRev1Breakdown : setRev2Breakdown;

  const activeTotal = useMemo(() => {
    return calculateReviewerTotal(activeBreakdown);
  }, [activeBreakdown]);

  // Handle slider changes
  const handleScoreChange = (pillar: PillarKey, value: number) => {
    setActiveBreakdown((prev) => ({
      ...prev,
      [pillar]: value,
      updated_at: new Date().toISOString(),
    }));
    setSaveStatus("idle");
  };

  // Handle Veto Toggle (Preserves slider point values in state!)
  const handleVetoToggle = (gateKey: VetoGateKey) => {
    setActiveBreakdown((prev) => {
      const currentKeys = prev.vetoKeys ?? [];
      const isAlreadyTripped = currentKeys.includes(gateKey);
      const nextKeys = isAlreadyTripped
        ? currentKeys.filter((k) => k !== gateKey)
        : [...currentKeys, gateKey];

      const nextReason = nextKeys
        .map((k) => VETO_GATES.find((g) => g.key === k)?.title)
        .filter(Boolean)
        .join("; ");

      return {
        ...prev,
        vetoTriggered: nextKeys.length > 0,
        vetoKeys: nextKeys,
        vetoReason: nextReason,
        updated_at: new Date().toISOString(),
      };
    });
    setSaveStatus("idle");
  };

  // Handle Notes change
  const handleNotesChange = (text: string) => {
    setActiveBreakdown((prev) => ({
      ...prev,
      notes: text,
      updated_at: new Date().toISOString(),
    }));
    setSaveStatus("idle");
  };

  // Save to offline localStorage & Firestore
  const handleSave = async () => {
    setSaveStatus("saving");
    try {
      await persistDualEvaluation(unitId, liveDualEvaluation);
      setSaveStatus("saved");
      setTimeout(() => setSaveStatus("idle"), 3000);
    } catch {
      setSaveStatus("idle");
    }
  };

  const theme = getMunicipalityTheme(building?.city);
  const isVetoTrippedByActive = Boolean(activeBreakdown.vetoTriggered);
  const anyVetoTripped = Boolean(liveDualEvaluation.vetoTriggered);

  if (!unit) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-12 text-center text-slate-300">
        <AlertTriangle className="mx-auto h-10 w-10 text-amber-400" />
        <h1 className="mt-3 text-xl font-bold text-white">Unit Not Found</h1>
        <p className="mt-1 text-sm text-slate-400">
          We could not resolve unit ID <code className="text-sky-300">{unitId}</code>.
        </p>
        <Link
          href="/"
          className="mt-6 inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-sm font-medium text-slate-200 hover:bg-slate-700"
        >
          <ArrowLeft className="h-4 w-4" />
          Return to Dashboard
        </Link>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-3xl px-4 py-6 pb-28 sm:px-6">
      {/* Navigation Header */}
      <div className="mb-4 flex items-center justify-between">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-400 transition hover:text-white"
        >
          <ArrowLeft className="h-4 w-4 text-sky-400" />
          Back to Listings
        </Link>

        <a
          href={unit.direct_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800/80 px-2 py-1 text-xs font-medium text-sky-300 transition hover:bg-sky-500/10 hover:text-white"
        >
          Portal Listing
          <ExternalLink className="h-3 w-3" />
        </a>
      </div>

      {/* Mobile Sticky Unit Summary Banner */}
      <header className="rounded-2xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl backdrop-blur">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${theme.badge}`}>
                {building?.city ?? "Westchester"}
              </span>
              <span className="text-xs text-slate-400">
                {building?.name ?? unit.building_slug}
              </span>
            </div>
            <h1 className="mt-1 text-2xl font-bold text-white">
              Unit #{unit.unit_number}
              {unit.floorplan_name && (
                <span className="ml-2 text-sm font-normal text-slate-400">
                  ({unit.floorplan_name})
                </span>
              )}
            </h1>
          </div>

          <div className="text-right">
            <div className="text-xs font-medium uppercase text-slate-400">Gross Rent</div>
            <div className="text-xl font-bold text-white">
              {unit.rent_monthly ? `$${unit.rent_monthly.toLocaleString()}/mo` : "Call for Price"}
            </div>
            {unit.net_effective_rent && unit.net_effective_rent !== unit.rent_monthly && (
              <div className="text-xs font-semibold text-emerald-400">
                Net Eff. ${unit.net_effective_rent.toLocaleString()}/mo
              </div>
            )}
          </div>
        </div>

        {/* Transit & Commute Highlights */}
        <div className="mt-4 grid grid-cols-2 gap-2 border-t border-slate-800/80 pt-3 sm:grid-cols-4">
          <div className="rounded-lg bg-slate-950/60 p-2 text-xs">
            <div className="flex items-center gap-1 text-slate-400">
              <Maximize2 className="h-3 w-3 text-sky-400" />
              <span>Layout</span>
            </div>
            <div className="mt-0.5 font-semibold text-slate-200">
              {unit.layout} &bull; {unit.sqft ? `${unit.sqft} sf` : "Sqft TBD"}
            </div>
          </div>

          <div className="rounded-lg bg-slate-950/60 p-2 text-xs">
            <div className="flex items-center gap-1 text-slate-400">
              <Footprints className="h-3.5 w-3.5 text-amber-400" />
              <span>Walk to Rail</span>
            </div>
            <div className="mt-0.5 font-semibold text-slate-200">
              {building?.walk_time_minutes ?? 5} min walk
            </div>
          </div>

          <div className="rounded-lg bg-slate-950/60 p-2 text-xs">
            <div className="flex items-center gap-1 text-slate-400">
              <TrainFront className="h-3.5 w-3.5 text-emerald-400" />
              <span>Grand Central</span>
            </div>
            <div className="mt-0.5 font-semibold text-slate-200">
              {building?.peak_commute_minutes ?? 33} min express
            </div>
          </div>

          <div className="rounded-lg bg-slate-950/60 p-2 text-xs">
            <div className="flex items-center gap-1 text-slate-400">
              <Calendar className="h-3.5 w-3.5 text-indigo-400" />
              <span>Availability</span>
            </div>
            <div className="mt-0.5 font-semibold text-slate-200">
              {unit.available_date ?? "Immediate"}
            </div>
          </div>
        </div>
      </header>

      {/* Reviewer Selector Toggle */}
      <div className="mt-6 flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/90 p-1.5 shadow-md">
        <button
          type="button"
          onClick={() => setActiveReviewer("zach")}
          className={`flex flex-1 items-center justify-center gap-2 rounded-lg py-2 text-sm font-semibold transition ${
            activeReviewer === "zach"
              ? "bg-sky-500/20 text-sky-200 shadow border border-sky-500/40"
              : "text-slate-400 hover:text-slate-200"
          }`}
        >
          <UserCheck className="h-4 w-4 text-sky-400" />
          <span>Zach&apos;s Scorecard</span>
          <span className="rounded-full bg-slate-900 px-2 py-0.5 text-xs font-mono font-bold text-sky-300">
            {calculateReviewerTotal(rev1Breakdown)}/100
          </span>
        </button>

        <button
          type="button"
          onClick={() => setActiveReviewer("ima")}
          className={`flex flex-1 items-center justify-center gap-2 rounded-lg py-2 text-sm font-semibold transition ${
            activeReviewer === "ima"
              ? "bg-purple-500/20 text-purple-200 shadow border border-purple-500/40"
              : "text-slate-400 hover:text-slate-200"
          }`}
        >
          <UserCheck className="h-4 w-4 text-purple-400" />
          <span>Ima&apos;s Scorecard</span>
          <span className="rounded-full bg-slate-900 px-2 py-0.5 text-xs font-mono font-bold text-purple-300">
            {calculateReviewerTotal(rev2Breakdown)}/100
          </span>
        </button>
      </div>

      {/* STEP 1: Pre-Score Veto Gates */}
      <section className="mt-6 rounded-2xl border border-slate-800 bg-slate-900/75 p-5 shadow-lg">
        <div className="flex items-center justify-between gap-2 border-b border-slate-800 pb-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-white">
              <ShieldAlert className="h-4 w-4 text-rose-400" />
              Step 1: Pre-Score Veto Gates
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Non-negotiable veto gates. If tripped, the unit is immediately archived as Disqualified.
            </p>
          </div>

          {isVetoTrippedByActive && (
            <span className="rounded-full border border-rose-500/50 bg-rose-500/20 px-2.5 py-0.5 text-xs font-bold text-rose-300">
              Veto Tripped
            </span>
          )}
        </div>

        {/* Veto Alert Banner if tripped */}
        {isVetoTrippedByActive && (
          <div className="mt-4 rounded-xl border border-rose-500/50 bg-rose-950/40 p-4">
            <div className="flex items-start gap-2.5">
              <AlertTriangle className="h-5 w-5 text-rose-400 shrink-0 mt-0.5" />
              <div>
                <h4 className="text-sm font-bold text-rose-200">
                  Unit Disqualified &bull; Archived to Tier 4
                </h4>
                <p className="mt-1 text-xs text-rose-300/90">
                  {activeBreakdown.vetoReason || "One or more non-negotiable threshold gates tripped."}
                </p>
                <p className="mt-1.5 text-[11px] text-rose-400/80">
                  Slider scores are preserved in state. If this veto was checked in error, toggle it off to restore rubric scoring.
                </p>
              </div>
            </div>
          </div>
        )}

        {/* 5 Veto Gate Switches */}
        <div className="mt-4 space-y-2.5">
          {VETO_GATES.map((gate) => {
            const isTripped = (activeBreakdown.vetoKeys ?? []).includes(gate.key);
            return (
              <div
                key={gate.key}
                onClick={() => handleVetoToggle(gate.key)}
                className={`flex cursor-pointer items-start justify-between gap-3 rounded-xl border p-3.5 transition ${
                  isTripped
                    ? "border-rose-500/60 bg-rose-950/30"
                    : "border-slate-800 bg-slate-950/50 hover:border-slate-700"
                }`}
              >
                <div className="flex-1">
                  <div className="flex items-center gap-2">
                    <span
                      className={`text-xs font-bold ${
                        isTripped ? "text-rose-300 line-through" : "text-white"
                      }`}
                    >
                      {gate.title}
                    </span>
                    {isTripped && (
                      <span className="rounded bg-rose-500/20 px-1.5 py-0.2 text-[10px] font-semibold text-rose-300">
                        TRIPPED
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    {gate.fullCriteria}
                  </p>
                </div>

                <button
                  type="button"
                  aria-pressed={isTripped}
                  className={`mt-1 flex h-5 w-9 shrink-0 items-center rounded-full p-0.5 transition ${
                    isTripped ? "bg-rose-500" : "bg-slate-700"
                  }`}
                >
                  <div
                    className={`h-4 w-4 rounded-full bg-white transition ${
                      isTripped ? "translate-x-4" : "translate-x-0"
                    }`}
                  />
                </button>
              </div>
            );
          })}
        </div>
      </section>

      {/* STEP 2: 100-Point Weighted Scoring Rubric */}
      <section className="mt-6 rounded-2xl border border-slate-800 bg-slate-900/75 p-5 shadow-lg">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-white">
              <SlidersHorizontal className="h-4 w-4 text-sky-400" />
              Step 2: 100-Point Scoring Rubric
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Rate across five weighted pillars. Total: {activeTotal} / 100 Points.
            </p>
          </div>

          <div className="text-right">
            <span
              className={`font-mono text-xl font-extrabold ${
                isVetoTrippedByActive
                  ? "text-rose-400"
                  : activeTotal >= 85
                  ? "text-emerald-400"
                  : activeTotal >= 75
                  ? "text-sky-400"
                  : "text-amber-400"
              }`}
            >
              {activeTotal}
            </span>
            <span className="text-xs text-slate-500">/100</span>
          </div>
        </div>

        {/* Disabled Overlay Notice when Veto Tripped */}
        {isVetoTrippedByActive ? (
          <div className="my-6 rounded-xl border border-rose-800/40 bg-rose-950/20 p-6 text-center text-rose-300">
            <AlertTriangle className="mx-auto h-8 w-8 text-rose-400" />
            <p className="mt-2 text-sm font-semibold">
              Scoring Rubric Bypassed (Unit Disqualified)
            </p>
            <p className="mt-1 text-xs text-rose-300/80">
              Clear the tripped veto gate above to re-activate the 100-point scorecard sliders.
            </p>
          </div>
        ) : (
          <div className="mt-5 space-y-6">
            {PILLARS.map((pillar) => {
              const currentScore = activeBreakdown[pillar.key] ?? 0;
              const maxPoints = pillar.weight;
              const isExpanded = expandedPillar === pillar.key;

              return (
                <div
                  key={pillar.key}
                  className="rounded-xl border border-slate-800/90 bg-slate-950/60 p-4 transition"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-bold text-white">
                        {pillar.name}
                      </span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-400">
                        Max {maxPoints} pts
                      </span>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className="font-mono text-base font-bold text-sky-300">
                        {currentScore}
                      </span>
                      <span className="text-xs text-slate-500">/ {maxPoints}</span>
                    </div>
                  </div>

                  <p className="mt-1 text-xs text-slate-400">
                    {pillar.description}
                  </p>

                  {/* Tactile Range Slider */}
                  <div className="mt-3">
                    <input
                      type="range"
                      min={0}
                      max={maxPoints}
                      step={1}
                      value={currentScore}
                      onChange={(e) =>
                        handleScoreChange(pillar.key, Number(e.target.value))
                      }
                      className="h-2.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-sky-400"
                    />

                    <div className="mt-1.5 flex justify-between text-[10px] text-slate-500 font-mono">
                      <span>0 pts</span>
                      <span>{Math.round(maxPoints / 2)} pts</span>
                      <span>{maxPoints} pts</span>
                    </div>
                  </div>

                  {/* Rubric Accordion Toggle */}
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedPillar(isExpanded ? null : pillar.key)
                    }
                    className="mt-3 inline-flex items-center gap-1 text-[11px] font-medium text-sky-400 hover:text-sky-300"
                  >
                    {isExpanded ? (
                      <>
                        <ChevronUp className="h-3.5 w-3.5" />
                        Hide Sub-Criteria Rubric
                      </>
                    ) : (
                      <>
                        <ChevronDown className="h-3.5 w-3.5" />
                        Inspect Sub-Criteria &amp; Points Breakdown
                      </>
                    )}
                  </button>

                  {/* Expanded Sub-Criteria Reference */}
                  {isExpanded && (
                    <div className="mt-3 space-y-2 border-t border-slate-800/80 pt-3">
                      {pillar.subCriteria.map((sub, idx) => (
                        <div
                          key={idx}
                          className="flex items-start justify-between gap-2 rounded-lg bg-slate-900/80 p-2 text-xs"
                        >
                          <div>
                            <span className="font-semibold text-slate-200">
                              {sub.label}
                            </span>
                            <p className="mt-0.5 text-[11px] text-slate-400">
                              {sub.description}
                            </p>
                          </div>
                          <span className="rounded bg-sky-950/70 px-1.5 py-0.5 font-mono text-[11px] font-bold text-sky-300 shrink-0">
                            {sub.points} pts
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}

            {/* Reviewer Tour Notes */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
              <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                {activeReviewer === "zach" ? "Zach" : "Ima"}&apos;s Tour Notes
                &amp; Observations
              </label>
              <textarea
                rows={3}
                value={activeBreakdown.notes ?? ""}
                onChange={(e) => handleNotesChange(e.target.value)}
                placeholder="Log notes on sound isolation, cat litter box placement, master bedroom clearances, or light..."
                className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
          </div>
        )}
      </section>

      {/* STEP 3: Dual-Reviewer Consensus Panel */}
      <section className="mt-6 rounded-2xl border border-slate-800 bg-slate-900/75 p-5 shadow-lg">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-white">
              <Sparkles className="h-4 w-4 text-emerald-400" />
              Step 3: Dual Consensus Synthesis
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Zachary &amp; Ima mutual agreement matrix &amp; tier protocol.
            </p>
          </div>

          <span
            className={`rounded-full border px-3 py-0.5 text-xs font-bold ${
              anyVetoTripped
                ? "border-rose-500/50 bg-rose-500/20 text-rose-300"
                : liveDualEvaluation.status === "consensus_ready"
                ? liveDualEvaluation.tier === "Top Contender"
                  ? "border-emerald-500/50 bg-emerald-500/20 text-emerald-300"
                  : liveDualEvaluation.tier === "Solid Backup"
                  ? "border-sky-500/50 bg-sky-500/20 text-sky-300"
                  : liveDualEvaluation.tier === "Split Decision"
                  ? "border-amber-500/50 bg-amber-500/20 text-amber-300"
                  : "border-slate-700 bg-slate-800 text-slate-300"
                : "border-indigo-500/40 bg-indigo-500/15 text-indigo-300"
            }`}
          >
            {anyVetoTripped
              ? "Tier 4: Cut / Disqualified"
              : liveDualEvaluation.status === "consensus_ready"
              ? liveDualEvaluation.tier
              : "Pending Partner Review"}
          </span>
        </div>

        {anyVetoTripped ? (
          <div className="mt-4 rounded-xl border border-rose-800/40 bg-rose-950/30 p-4 text-xs text-rose-300">
            <p className="font-bold">
              Action Protocol &bull; Tier 4: Cut / Pass
            </p>
            <p className="mt-1 text-[11px] text-rose-300/80">
              Unit tripped pre-score veto criteria. Archive to historical reference; remove from active monitoring.
            </p>
          </div>
        ) : liveDualEvaluation.status === "consensus_ready" ? (
          <div className="mt-4">
            {/* Metrics Grid */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] text-slate-400">Zach&apos;s Score</div>
                <div className="mt-0.5 font-mono text-lg font-bold text-sky-400">
                  {calculateReviewerTotal(rev1Breakdown)}
                  <span className="text-xs text-slate-500">/100</span>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] text-slate-400">Ima&apos;s Score</div>
                <div className="mt-0.5 font-mono text-lg font-bold text-purple-400">
                  {calculateReviewerTotal(rev2Breakdown)}
                  <span className="text-xs text-slate-500">/100</span>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] text-slate-400">Composite Score</div>
                <div className="mt-0.5 font-mono text-lg font-bold text-white">
                  {liveDualEvaluation.compositeScore?.toFixed(1)}
                  <span className="text-xs text-slate-500">/100</span>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                <div className="text-[11px] text-slate-400">Divergence (Δ)</div>
                <div
                  className={`mt-0.5 font-mono text-lg font-bold ${
                    (liveDualEvaluation.divergenceDelta ?? 0) <= 8
                      ? "text-emerald-400"
                      : "text-amber-400"
                  }`}
                >
                  {liveDualEvaluation.divergenceDelta?.toFixed(1)} pts
                </div>
              </div>
            </div>

            {/* Action Protocol Card */}
            <div
              className={`mt-3 rounded-xl border p-3.5 text-xs ${
                liveDualEvaluation.tier === "Top Contender"
                  ? "border-emerald-500/40 bg-emerald-950/25 text-emerald-200"
                  : liveDualEvaluation.tier === "Solid Backup"
                  ? "border-sky-500/40 bg-sky-950/25 text-sky-200"
                  : liveDualEvaluation.tier === "Split Decision"
                  ? "border-amber-500/40 bg-amber-950/25 text-amber-200"
                  : "border-slate-700 bg-slate-900/60 text-slate-300"
              }`}
            >
              <span className="font-bold">
                Action Protocol &bull; {liveDualEvaluation.tier}:
              </span>
              <p className="mt-1 text-[11px] text-slate-300">
                {liveDualEvaluation.tier === "Top Contender" &&
                  "Shortlist immediately; monitor daily price drops and prepare application documents."}
                {liveDualEvaluation.tier === "Solid Backup" &&
                  "Retain on active tracker; viable if top contender falls through or offers deep concessions."}
                {liveDualEvaluation.tier === "Split Decision" &&
                  "High friction unit. Review category deltas below to isolate the disagreement."}
                {liveDualEvaluation.tier === "Archived" &&
                  "Archive to historical reference; remove from active monitoring."}
              </p>
            </div>

            {/* Category Comparison Breakdown */}
            <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <h4 className="text-xs font-semibold text-slate-300 mb-2">
                Pillar-by-Pillar Comparison
              </h4>
              <div className="space-y-2">
                {PILLARS.map((p) => {
                  const s1 = rev1Breakdown[p.key] ?? 0;
                  const s2 = rev2Breakdown[p.key] ?? 0;
                  const diff = Math.abs(s1 - s2);
                  return (
                    <div
                      key={p.key}
                      className="flex items-center justify-between gap-2 text-xs"
                    >
                      <span className="text-slate-400">{p.name}</span>
                      <div className="flex items-center gap-3 font-mono">
                        <span className="text-sky-300">Z: {s1}</span>
                        <span className="text-purple-300">I: {s2}</span>
                        <span
                          className={`rounded px-1.5 py-0.2 text-[10px] font-semibold ${
                            diff > 3
                              ? "bg-amber-500/20 text-amber-300"
                              : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          Δ {diff}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        ) : (
          <div className="mt-4 rounded-xl border border-indigo-500/30 bg-indigo-950/20 p-4 text-xs">
            <div className="flex items-center gap-2 text-indigo-300 font-semibold">
              <Clock className="h-4 w-4 text-indigo-400" />
              <span>
                {liveDualEvaluation.pendingReviewer === "Ima"
                  ? "Zach Completed Tour Rating &bull; Awaiting Ima"
                  : "Ima Completed Tour Rating &bull; Awaiting Zach"}
              </span>
            </div>
            <p className="mt-1 text-[11px] text-slate-400">
              Composite score, divergence delta, and consensus tier will unlock once both partners have submitted their ratings.
            </p>
          </div>
        )}
      </section>

      {/* Sticky Bottom Save & Sync Action Bar */}
      <div className="fixed bottom-0 left-0 right-0 z-50 border-t border-slate-800 bg-slate-950/95 p-3.5 backdrop-blur">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            {saveStatus === "saved" ? (
              <span className="inline-flex items-center gap-1 font-semibold text-emerald-400">
                <CheckCircle2 className="h-4 w-4" />
                Saved to Cloud &amp; Offline Cache
              </span>
            ) : saveStatus === "saving" ? (
              <span className="inline-flex items-center gap-1 text-sky-400">
                <Clock className="h-4 w-4 animate-spin" />
                Saving Evaluation...
              </span>
            ) : (
              <span>Offline Cache Active</span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <Link
              href="/"
              className="rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-2 text-xs font-semibold text-slate-300 transition hover:bg-slate-700 hover:text-white"
            >
              Done
            </Link>

            <button
              type="button"
              onClick={handleSave}
              disabled={saveStatus === "saving"}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-4 py-2 text-xs font-bold text-white shadow-md transition hover:bg-sky-400 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              Save Evaluation
            </button>
          </div>
        </div>
      </div>
    </main>
  );
}

