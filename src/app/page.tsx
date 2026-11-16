"use client";

import { useEffect, useMemo, useState } from "react";
import { collection, getDocs } from "firebase/firestore";
import {
  ArrowUpDown,
  Building2,
  Calendar,
  Cat,
  Database,
  HeartHandshake,
  Layers,
  Star,
  Users,
  X,
} from "lucide-react";
import { BuildingGrid } from "@/components/BuildingGrid";
import { FilterBar } from "@/components/FilterBar";
import {
  isWithinAprilTargetWindow,
  UnitCard,
} from "@/components/UnitCard";
import { SEED_BUILDINGS, SEED_UNITS } from "@/data/seed-buildings";
import { db, isFirebaseConfigured } from "@/lib/firebase";
import { sortUnits, SORT_OPTIONS } from "@/lib/pricing";
import { getOfflineEvaluation } from "@/lib/scoring";
import type {
  Building,
  FilterState,
  Unit,
  UnitSortOption,
} from "@/types/database";

export default function HomePage() {
  const [buildings, setBuildings] = useState<Building[]>(SEED_BUILDINGS);
  const [units, setUnits] = useState<Unit[]>(SEED_UNITS);
  const [firestoreStatus, setFirestoreStatus] = useState<
    "connecting" | "live" | "fallback"
  >(isFirebaseConfigured ? "connecting" : "fallback");

  const [filters, setFilters] = useState<FilterState>({
    cities: [],
    line: "ALL",
    maxWalkMinutes: 15,
    aprilWindowOnly: false,
    mutualShortlistOnly: false,
    selectedBuildingSlug: null,
    sortBy: "rent_asc",
  });

  useEffect(() => {
    // Enrich initial seed units with any cached tour evaluations
    setUnits((prev) =>
      prev.map((u) => {
        const offline = getOfflineEvaluation(u.id);
        return offline ? { ...u, dualEvaluation: offline } : u;
      })
    );

    const firestoreDb = db;
    if (!firestoreDb) {
      setFirestoreStatus("fallback");
      return;
    }

    let cancelled = false;

    async function loadFirestoreCollections() {
      if (!firestoreDb) return;
      try {
        const [buildingsSnap, unitsSnap] = await Promise.all([
          getDocs(collection(firestoreDb, "buildings")),
          getDocs(collection(firestoreDb, "units")),
        ]);

        if (cancelled) return;

        if (!buildingsSnap.empty) {
          const loadedBuildings = buildingsSnap.docs.map(
            (docSnap) => docSnap.data() as Building
          );
          setBuildings(loadedBuildings);
        }

        if (!unitsSnap.empty) {
          const loadedUnits = unitsSnap.docs.map((docSnap) => {
            const data = docSnap.data() as Unit;
            const offline = getOfflineEvaluation(docSnap.id);
            return {
              ...data,
              id: docSnap.id,
              dualEvaluation: offline ?? data.dualEvaluation,
            };
          });
          setUnits(loadedUnits);
        }

        setFirestoreStatus("live");
      } catch (err) {
        console.warn("Using local seed fallback (Firestore fetch error):", err);
        if (!cancelled) {
          setFirestoreStatus("fallback");
        }
      }
    }

    loadFirestoreCollections();

    return () => {
      cancelled = true;
    };
  }, []);

  const buildingMap = useMemo(() => {
    const map = new Map<string, Building>();
    for (const b of buildings) {
      map.set(b.slug, b);
    }
    return map;
  }, [buildings]);

  const filteredBuildings = useMemo(() => {
    return buildings.filter((b) => {
      if (filters.cities.length > 0 && !filters.cities.includes(b.city)) {
        return false;
      }
      if (filters.line !== "ALL" && b.line !== filters.line) {
        return false;
      }
      if (b.walk_time_minutes > filters.maxWalkMinutes) {
        return false;
      }
      return true;
    });
  }, [buildings, filters.cities, filters.line, filters.maxWalkMinutes]);

  const filteredBuildingSlugs = useMemo(
    () => new Set(filteredBuildings.map((b) => b.slug)),
    [filteredBuildings]
  );

  const activeUnits = useMemo(() => {
    return units.filter((u) => u.is_active);
  }, [units]);

  const unitsMatchingToggles = useMemo(() => {
    return activeUnits.filter((u) => {
      if (
        filters.aprilWindowOnly &&
        !isWithinAprilTargetWindow(u.available_date)
      ) {
        return false;
      }

      if (filters.mutualShortlistOnly) {
        const isMutual =
          u.evaluations?.zach?.status === "Shortlist" &&
          u.evaluations?.ima?.status === "Shortlist";
        if (!isMutual) return false;
      }

      return true;
    });
  }, [activeUnits, filters.aprilWindowOnly, filters.mutualShortlistOnly]);

  const filteredUnits = useMemo(() => {
    return unitsMatchingToggles.filter((u) => {
      if (!filteredBuildingSlugs.has(u.building_slug)) return false;

      if (
        filters.selectedBuildingSlug &&
        u.building_slug !== filters.selectedBuildingSlug
      ) {
        return false;
      }

      return true;
    });
  }, [
    unitsMatchingToggles,
    filteredBuildingSlugs,
    filters.selectedBuildingSlug,
  ]);

  const sortedUnits = useMemo(() => {
    return sortUnits(filteredUnits, filters.sortBy, buildingMap);
  }, [filteredUnits, filters.sortBy, buildingMap]);

  const mutualShortlistCount = useMemo(() => {
    return activeUnits.filter(
      (u) =>
        u.evaluations?.zach?.status === "Shortlist" &&
        u.evaluations?.ima?.status === "Shortlist"
    ).length;
  }, [activeUnits]);

  const topContendersCount = useMemo(() => {
    return activeUnits.filter(
      (u) =>
        !u.dualEvaluation?.vetoTriggered &&
        u.dualEvaluation?.status === "consensus_ready" &&
        u.dualEvaluation?.tier === "Top Contender"
    ).length;
  }, [activeUnits]);

  return (
    <main className="mx-auto max-w-7xl px-6 py-10">
      {/* Header Banner */}
      <header className="mb-8 rounded-2xl border border-slate-800 bg-slate-900/75 p-8 shadow-xl backdrop-blur">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
                <Database className="h-3.5 w-3.5" />
                {firestoreStatus === "live"
                  ? "Cloud Firestore Connected"
                  : firestoreStatus === "connecting"
                  ? "Connecting to Firestore..."
                  : "Firestore Seed Ready"}
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-200">
                <Star className="h-3.5 w-3.5 fill-emerald-400 text-emerald-400" />
                {topContendersCount} Top Contenders
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/30 bg-rose-500/10 px-3 py-1 text-xs font-medium text-rose-200">
                <HeartHandshake className="h-3.5 w-3.5 text-rose-400" />
                {mutualShortlistCount} Mutual Shortlisted
              </span>
            </div>

            <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              Westchester Luxury 2BR Tracker
            </h1>
            <p className="mt-2 max-w-2xl text-sm text-slate-400">
              Google Cloud Firestore-backed apartment discovery, Grand Central
              commute analysis, and dual-reviewer evaluation system for Zachary
              &amp; Ima.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Calendar className="h-4 w-4 text-sky-400" />
                Move-In Window
              </div>
              <p className="mt-1 text-sm font-semibold text-white">
                Apr 15–30, 2027
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Building2 className="h-4 w-4 text-indigo-400" />
                Target Layout
              </div>
              <p className="mt-1 text-sm font-semibold text-white">
                2BR / 2BA &amp; 1BA
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Cat className="h-4 w-4 text-amber-400" />
                Pet Policy
              </div>
              <p className="mt-1 text-sm font-semibold text-white">
                2 Cats Allowed
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Users className="h-4 w-4 text-emerald-400" />
                Dual Reviewers
              </div>
              <p className="mt-1 text-sm font-semibold text-white">
                Zach &amp; Ima
              </p>
            </div>
          </div>
        </div>
      </header>

      {/* Interactive Filter Bar */}
      <FilterBar
        filters={filters}
        onChange={setFilters}
        totalBuildings={buildings.length}
        filteredBuildingsCount={filteredBuildings.length}
        totalUnits={activeUnits.length}
        filteredUnitsCount={filteredUnits.length}
      />

      {/* Section 1: 2BR Listings Grid */}
      <section className="mb-12">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-xl font-semibold text-white">
              <Layers className="h-5 w-5 text-sky-400" />
              2BR Available Listings ({sortedUnits.length})
            </h2>
            <p className="text-xs text-slate-400">
              Live unit inventory across Westchester luxury communities with automated price/sq ft and fee estimations.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {filters.selectedBuildingSlug && (
              <button
                type="button"
                onClick={() =>
                  setFilters({ ...filters, selectedBuildingSlug: null })
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-1.5 text-xs font-medium text-sky-200 transition hover:bg-sky-500/25"
              >
                Filtering by:{" "}
                <strong>
                  {buildingMap.get(filters.selectedBuildingSlug)?.name ??
                    filters.selectedBuildingSlug}
                </strong>
                <X className="h-3.5 w-3.5" />
              </button>
            )}

            <div className="flex items-center gap-2">
              <label
                htmlFor="inspector-sort-select"
                className="flex items-center gap-1 text-xs text-slate-400"
              >
                <ArrowUpDown className="h-3.5 w-3.5 text-sky-400" />
                Sort:
              </label>
              <select
                id="inspector-sort-select"
                value={filters.sortBy}
                onChange={(e) =>
                  setFilters({
                    ...filters,
                    sortBy: e.target.value as UnitSortOption,
                  })
                }
                className="rounded-lg border border-slate-700 bg-slate-800/90 px-2.5 py-1 text-xs font-medium text-slate-200 shadow-sm transition hover:border-slate-600 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
              >
                {SORT_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {sortedUnits.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-10 text-center">
            <p className="text-sm font-medium text-slate-300">
              No 2-bedroom units match your current filter selection.
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Try toggling off the April 15–30 window filter or selecting
              &ldquo;Reset Filters&rdquo; above.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3">
            {sortedUnits.map((unit) => (
              <UnitCard
                key={unit.id}
                unit={unit}
                building={buildingMap.get(unit.building_slug)}
              />
            ))}
          </div>
        )}
      </section>

      {/* Section 2: Target Luxury Properties Grid */}
      <section>
        <div className="mb-5 flex items-center justify-between">
          <div>
            <h2 className="text-xl font-semibold text-white">
              Target Luxury Properties ({filteredBuildings.length})
            </h2>
            <p className="text-xs text-slate-400">
              Click a building&apos;s unit count button to filter the Unit
              Inspector above to that property.
            </p>
          </div>
        </div>

        <BuildingGrid
          buildings={filteredBuildings}
          units={unitsMatchingToggles}
          selectedBuildingSlug={filters.selectedBuildingSlug}
          onSelectBuilding={(slug) =>
            setFilters({ ...filters, selectedBuildingSlug: slug })
          }
        />
      </section>
    </main>
  );
}
