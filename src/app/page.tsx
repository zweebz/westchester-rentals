"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { collection, doc, getDocs, setDoc } from "firebase/firestore";
import {
  Building2,
  Calendar,
  Cat,
  Columns2,
  Layers,
  LayoutGrid,
  LogOut,
  Map as MapIcon,
  X,
} from "lucide-react";
import { useAuth } from "@/components/AuthGate";
import { BaselineApartmentBanner } from "@/components/BaselineApartmentBanner";
import { BuildingGrid } from "@/components/BuildingGrid";
import { FilterBar } from "@/components/FilterBar";
import { ImasFeedbackModal } from "@/components/ImasFeedbackModal";
import { SortControls } from "@/components/SortControls";
import {
  isWithinAprilTargetWindow,
  UnitCard,
} from "@/components/UnitCard";
import {
  BASELINE_BUILDING,
  BASELINE_UNIT,
  SEED_BUILDINGS,
  SEED_UNITS,
} from "@/data/seed-buildings";
import { db } from "@/lib/firebase";
import { sortUnits } from "@/lib/pricing";
import { getOfflineEvaluation } from "@/lib/scoring";
import {
  DEFAULT_MAX_WALK_MINUTES,
  type Building,
  type FilterState,
  type Unit,
  type ViewMode,
} from "@/types/database";

const BuildingsMapView = dynamic(
  () =>
    import("@/components/BuildingsMapView").then((mod) => mod.BuildingsMapView),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[520px] w-full items-center justify-center rounded-2xl border border-slate-800 bg-slate-900/60 text-sm text-slate-400">
        Loading interactive map...
      </div>
    ),
  }
);

function isPricedOrBaselineUnit(unit: Unit): boolean {
  if (unit.is_baseline) return true;
  return (
    typeof unit.rent_monthly === "number" &&
    Number.isFinite(unit.rent_monthly) &&
    unit.rent_monthly > 0
  );
}

export default function HomePage() {
  const { user, displayName, signOut } = useAuth();
  const [buildings, setBuildings] = useState<Building[]>(SEED_BUILDINGS);
  const [units, setUnits] = useState<Unit[]>(() =>
    SEED_UNITS.filter(isPricedOrBaselineUnit)
  );
  const [viewMode, setViewMode] = useState<ViewMode>("list");
  const mapsApiKey = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY || "";

  const [filters, setFilters] = useState<FilterState>({
    cities: [],
    buildingSlugs: [],
    line: "ALL",
    maxWalkMinutes: DEFAULT_MAX_WALK_MINUTES,
    aprilWindowOnly: false,
    favoritesOnly: false,
    showBaseline: true,
    selectedBuildingSlug: null,
    sortBy: "price",
    sortDirection: "asc",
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
          const hasBaseline = loadedBuildings.some(
            (b) => b.is_baseline || b.slug === BASELINE_BUILDING.slug
          );
          setBuildings(
            hasBaseline
              ? loadedBuildings
              : [...loadedBuildings, BASELINE_BUILDING]
          );
        }

        if (!unitsSnap.empty) {
          const loadedUnits = unitsSnap.docs
            .map((docSnap) => {
              const data = docSnap.data() as Unit;
              const offline = getOfflineEvaluation(docSnap.id);
              return {
                ...data,
                id: docSnap.id,
                dualEvaluation: offline ?? data.dualEvaluation,
              };
            })
            .filter(isPricedOrBaselineUnit);
          const hasBaselineUnit = loadedUnits.some(
            (u) => u.is_baseline || u.id === BASELINE_UNIT.id
          );
          setUnits(
            hasBaselineUnit ? loadedUnits : [BASELINE_UNIT, ...loadedUnits]
          );
        }
      } catch (err) {
        console.warn("Using local seed fallback (Firestore fetch error):", err);
      }
    }

    loadFirestoreCollections();

    return () => {
      cancelled = true;
    };
  }, []);

  const baselineBuilding = useMemo(
    () => buildings.find((b) => b.is_baseline) ?? BASELINE_BUILDING,
    [buildings]
  );

  const baselineUnit = useMemo(
    () => units.find((u) => u.is_baseline) ?? BASELINE_UNIT,
    [units]
  );

  const westchesterBuildings = useMemo(
    () => buildings.filter((b) => !b.is_baseline),
    [buildings]
  );

  // Prune any stale building selections that fall outside the currently selected municipalities
  useEffect(() => {
    if (filters.cities.length === 0) return;

    const allowedSlugs = new Set(
      westchesterBuildings
        .filter((b) => (filters.cities as string[]).includes(b.city))
        .map((b) => b.slug)
    );

    const hasOutOfScopeSlugs = filters.buildingSlugs.some(
      (slug) => !allowedSlugs.has(slug)
    );
    const selectedOutOfScope =
      filters.selectedBuildingSlug !== null &&
      !allowedSlugs.has(filters.selectedBuildingSlug);

    if (hasOutOfScopeSlugs || selectedOutOfScope) {
      setFilters((prev) => ({
        ...prev,
        buildingSlugs: prev.buildingSlugs.filter((slug) =>
          allowedSlugs.has(slug)
        ),
        selectedBuildingSlug:
          prev.selectedBuildingSlug &&
          allowedSlugs.has(prev.selectedBuildingSlug)
            ? prev.selectedBuildingSlug
            : null,
      }));
    }
  }, [
    filters.cities,
    filters.buildingSlugs,
    filters.selectedBuildingSlug,
    westchesterBuildings,
  ]);

  const buildingsBySlug = useMemo(() => {
    const map = new Map<string, Building>();
    for (const b of buildings) {
      map.set(b.slug, b);
    }
    return map;
  }, [buildings]);
  const buildingMap = buildingsBySlug;

  const filteredBuildings = useMemo(() => {
    return westchesterBuildings.filter((b) => {
      if (
        filters.cities.length > 0 &&
        !(filters.cities as string[]).includes(b.city)
      ) {
        return false;
      }
      if (
        filters.buildingSlugs.length > 0 &&
        !filters.buildingSlugs.includes(b.slug)
      ) {
        return false;
      }
      if (filters.line !== "ALL" && b.line !== filters.line) {
        return false;
      }
      const walkTime = b.station_walk_minutes ?? b.walk_time_minutes;
      if (walkTime > filters.maxWalkMinutes) {
        return false;
      }
      if (filters.favoritesOnly && b.is_favorite !== true) {
        return false;
      }
      return true;
    });
  }, [
    westchesterBuildings,
    filters.cities,
    filters.buildingSlugs,
    filters.line,
    filters.maxWalkMinutes,
    filters.favoritesOnly,
  ]);

  const filteredBuildingSlugs = useMemo(
    () => new Set(filteredBuildings.map((b) => b.slug)),
    [filteredBuildings]
  );

  const activeUnits = useMemo(() => {
    return units.filter(
      (u) =>
        u.is_active &&
        !u.is_baseline &&
        typeof u.rent_monthly === "number" &&
        Number.isFinite(u.rent_monthly) &&
        u.rent_monthly > 0
    );
  }, [units]);

  const unitCountsByBuilding = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const b of westchesterBuildings) {
      counts[b.slug] = 0;
    }
    for (const u of activeUnits) {
      counts[u.building_slug] = (counts[u.building_slug] ?? 0) + 1;
    }
    return counts;
  }, [westchesterBuildings, activeUnits]);

  const unitsMatchingToggles = useMemo(() => {
    return activeUnits.filter((u) => {
      if (
        filters.aprilWindowOnly &&
        !isWithinAprilTargetWindow(u.available_date)
      ) {
        return false;
      }

      return true;
    });
  }, [activeUnits, filters.aprilWindowOnly]);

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
    return sortUnits(
      filteredUnits,
      filters.sortBy,
      buildingMap,
      filters.sortDirection
    );
  }, [filteredUnits, filters.sortBy, filters.sortDirection, buildingMap]);

  const handleToggleFavorite = useCallback(
    async (buildingSlug: string) => {
      const target = buildingsBySlug.get(buildingSlug);
      if (!target || target.is_baseline) return;

      const previousValue = Boolean(target.is_favorite);
      const nextValue = !previousValue;

      // Optimistic local state update
      setBuildings((prev) =>
        prev.map((b) =>
          b.slug === buildingSlug ? { ...b, is_favorite: nextValue } : b
        )
      );

      if (!db) return;

      try {
        await setDoc(
          doc(db, "buildings", buildingSlug),
          { is_favorite: nextValue },
          { merge: true }
        );
      } catch (err) {
        console.error(
          `Failed to persist favorite status for ${buildingSlug}:`,
          err
        );
        // Revert optimistic update on failure
        setBuildings((prev) =>
          prev.map((b) =>
            b.slug === buildingSlug ? { ...b, is_favorite: previousValue } : b
          )
        );
      }
    },
    [buildingsBySlug]
  );

  return (
    <main className="mx-auto max-w-7xl px-3.5 py-5 sm:px-6 sm:py-10">
      {/* Header Banner */}
      <header className="mb-5 rounded-2xl border border-slate-800 bg-slate-900/75 p-4 shadow-xl backdrop-blur sm:mb-8 sm:p-8">
        <div className="flex flex-col justify-between gap-4 sm:gap-6 lg:flex-row lg:items-center">
          <div className="flex flex-wrap items-center gap-2.5 sm:gap-3">
            <h1 className="text-2xl font-bold tracking-tight text-white sm:text-4xl">
              Westchester Luxury 2BR Tracker
            </h1>
            <ImasFeedbackModal />
            {user && (
              <div className="inline-flex items-center gap-2 rounded-xl border border-slate-700/80 bg-slate-950/80 px-2.5 py-1 text-xs text-slate-300 sm:px-3 sm:py-1.5">
                <span>
                  <span className="hidden sm:inline">Signed in as </span>
                  <strong className="text-white">{displayName}</strong>
                </span>
                <button
                  type="button"
                  onClick={() => void signOut()}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800/80 px-2 py-1 text-[11px] font-medium text-slate-300 transition hover:border-slate-600 hover:bg-slate-700 hover:text-white cursor-pointer"
                >
                  <LogOut className="h-3 w-3" />
                  Sign out
                </button>
              </div>
            )}
          </div>

          <div className="grid grid-cols-3 gap-2 sm:gap-3">
            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-2.5 sm:p-3.5">
              <div className="flex items-center gap-1.5 text-[11px] text-slate-400 sm:gap-2 sm:text-xs">
                <Calendar className="h-3.5 w-3.5 shrink-0 text-sky-400 sm:h-4 sm:w-4" />
                <span className="truncate">Move-In</span>
              </div>
              <p className="mt-1 text-xs font-semibold text-white sm:text-sm">
                Apr 15–30, 2027
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-2.5 sm:p-3.5">
              <div className="flex items-center gap-1.5 text-[11px] text-slate-400 sm:gap-2 sm:text-xs">
                <Building2 className="h-3.5 w-3.5 shrink-0 text-indigo-400 sm:h-4 sm:w-4" />
                <span className="truncate">Layout</span>
              </div>
              <p className="mt-1 text-xs font-semibold text-white sm:text-sm">
                2BR / 2BA &amp; 1BA
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-2.5 sm:p-3.5">
              <div className="flex items-center gap-1.5 text-[11px] text-slate-400 sm:gap-2 sm:text-xs">
                <Cat className="h-3.5 w-3.5 shrink-0 text-amber-400 sm:h-4 sm:w-4" />
                <span className="truncate">Pets</span>
              </div>
              <p className="mt-1 text-xs font-semibold text-white sm:text-sm">
                2 Cats Allowed
              </p>
            </div>
          </div>
        </div>
      </header>

      {/* Interactive Filter Bar */}
      <FilterBar
        filters={filters}
        onChange={setFilters}
        buildings={westchesterBuildings}
        unitCountsByBuilding={unitCountsByBuilding}
        totalBuildings={westchesterBuildings.length}
        filteredBuildingsCount={filteredBuildings.length}
        totalUnits={activeUnits.length}
        filteredUnitsCount={filteredUnits.length}
      />

      {/* View Switcher UI */}
      <div className="mb-5 flex flex-col gap-3 sm:mb-6 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between sm:gap-4">
        <div className="grid w-full grid-cols-3 items-center gap-1 rounded-xl border border-slate-800 bg-slate-900/80 p-1 backdrop-blur shadow-sm sm:flex sm:w-auto">
          <button
            type="button"
            onClick={() => setViewMode("list")}
            aria-label="List View"
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-2.5 py-2 text-xs font-semibold transition sm:gap-2 sm:px-3.5 sm:py-1.5 cursor-pointer ${
              viewMode === "list"
                ? "bg-sky-500 text-white shadow-md shadow-sky-500/20"
                : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50"
            }`}
          >
            <LayoutGrid className="h-4 w-4" />
            <span>
              List<span className="hidden sm:inline"> View</span>
            </span>
          </button>

          <button
            type="button"
            onClick={() => setViewMode("map")}
            aria-label="Map View"
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-2.5 py-2 text-xs font-semibold transition sm:gap-2 sm:px-3.5 sm:py-1.5 cursor-pointer ${
              viewMode === "map"
                ? "bg-sky-500 text-white shadow-md shadow-sky-500/20"
                : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50"
            }`}
          >
            <MapIcon className="h-4 w-4" />
            <span>
              Map<span className="hidden sm:inline"> View</span>
            </span>
          </button>

          <button
            type="button"
            onClick={() => setViewMode("split")}
            aria-label="Split View"
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-2.5 py-2 text-xs font-semibold transition sm:gap-2 sm:px-3.5 sm:py-1.5 cursor-pointer ${
              viewMode === "split"
                ? "bg-sky-500 text-white shadow-md shadow-sky-500/20"
                : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50"
            }`}
          >
            <Columns2 className="h-4 w-4" />
            <span>
              Split<span className="hidden sm:inline"> View</span>
            </span>
          </button>
        </div>

        <div className="text-xs text-slate-400">
          Showing{" "}
          <span className="font-semibold text-slate-200">
            {filteredUnits.length}
          </span>{" "}
          units across{" "}
          <span className="font-semibold text-slate-200">
            {filteredBuildings.length}
          </span>{" "}
          properties
        </div>
      </div>

      {/* Mode 1: List View */}
      {viewMode === "list" && (
        <>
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
                      setFilters((prev) => ({
                        ...prev,
                        selectedBuildingSlug: null,
                      }))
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

                <SortControls
                  selectId="inspector-sort-select"
                  label="Sort:"
                  sortBy={filters.sortBy}
                  sortDirection={filters.sortDirection}
                  onSortChange={(sortBy, sortDirection) =>
                    setFilters((prev) => ({ ...prev, sortBy, sortDirection }))
                  }
                  compact
                />
              </div>
            </div>

            {filters.showBaseline && (
              <BaselineApartmentBanner
                unit={baselineUnit}
                building={baselineBuilding}
              />
            )}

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
                    building={buildingsBySlug.get(unit.building_slug)}
                    baselineUnit={baselineUnit}
                    baselineBuilding={baselineBuilding}
                    onToggleFavorite={handleToggleFavorite}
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
                setFilters((prev) => ({ ...prev, selectedBuildingSlug: slug }))
              }
              onToggleFavorite={handleToggleFavorite}
              mapsApiKey={mapsApiKey}
            />
          </section>
        </>
      )}

      {/* Mode 2: Map View */}
      {viewMode === "map" && (
        <div className="space-y-8">
          <section>
            <BuildingsMapView
              buildings={filteredBuildings}
              units={unitsMatchingToggles}
              baselineBuilding={filters.showBaseline ? baselineBuilding : null}
              baselineUnit={filters.showBaseline ? baselineUnit : null}
              selectedBuildingSlug={filters.selectedBuildingSlug}
              onSelectBuilding={(slug: string | null) =>
                setFilters((prev) => ({ ...prev, selectedBuildingSlug: slug }))
              }
              onToggleFavorite={handleToggleFavorite}
              mapsApiKey={mapsApiKey}
              className="h-[62dvh] min-h-[360px] w-full sm:h-[560px]"
            />
          </section>

          <section>
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="flex items-center gap-2 text-xl font-semibold text-white">
                  <Layers className="h-5 w-5 text-sky-400" />
                  {filters.selectedBuildingSlug
                    ? `${buildingMap.get(filters.selectedBuildingSlug)?.name ?? "Building"} Units (${sortedUnits.length})`
                    : `2BR Available Listings (${sortedUnits.length})`}
                </h2>
                <p className="text-xs text-slate-400">
                  {filters.selectedBuildingSlug
                    ? `Showing available 2-bedroom floorplans for ${buildingMap.get(filters.selectedBuildingSlug)?.name}. Click another marker or clear selection to view all.`
                    : "Select any building marker on the map to filter units to that property."}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                {filters.selectedBuildingSlug && (
                  <button
                    type="button"
                    onClick={() =>
                      setFilters((prev) => ({
                        ...prev,
                        selectedBuildingSlug: null,
                      }))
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

                <SortControls
                  selectId="map-sort-select"
                  label="Sort:"
                  sortBy={filters.sortBy}
                  sortDirection={filters.sortDirection}
                  onSortChange={(sortBy, sortDirection) =>
                    setFilters((prev) => ({ ...prev, sortBy, sortDirection }))
                  }
                  compact
                />
              </div>
            </div>

            {filters.showBaseline && (
              <BaselineApartmentBanner
                unit={baselineUnit}
                building={baselineBuilding}
              />
            )}

            {sortedUnits.length === 0 ? (
              <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-10 text-center">
                <p className="text-sm font-medium text-slate-300">
                  {filters.selectedBuildingSlug
                    ? `No active 2-bedroom units found for ${buildingMap.get(filters.selectedBuildingSlug)?.name ?? "selected building"}.`
                    : "No 2-bedroom units match your current filter selection."}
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
                    building={buildingsBySlug.get(unit.building_slug)}
                    baselineUnit={baselineUnit}
                    baselineBuilding={baselineBuilding}
                    onToggleFavorite={handleToggleFavorite}
                  />
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* Mode 3: Split View */}
      {viewMode === "split" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 lg:gap-6 items-start">
          <div className="lg:col-span-7 lg:sticky lg:top-4">
            <BuildingsMapView
              buildings={filteredBuildings}
              units={unitsMatchingToggles}
              baselineBuilding={filters.showBaseline ? baselineBuilding : null}
              baselineUnit={filters.showBaseline ? baselineUnit : null}
              selectedBuildingSlug={filters.selectedBuildingSlug}
              onSelectBuilding={(slug: string | null) =>
                setFilters((prev) => ({ ...prev, selectedBuildingSlug: slug }))
              }
              onToggleFavorite={handleToggleFavorite}
              mapsApiKey={mapsApiKey}
              className="h-[46dvh] min-h-[300px] w-full rounded-2xl shadow-xl lg:h-[680px]"
            />
          </div>

          <div className="lg:col-span-5 flex flex-col space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-900/60 p-3">
              <div className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-sky-400" />
                <span className="text-sm font-semibold text-white">
                  {filters.selectedBuildingSlug
                    ? `${buildingMap.get(filters.selectedBuildingSlug)?.name ?? "Building"} (${sortedUnits.length})`
                    : `Units (${sortedUnits.length})`}
                </span>
              </div>

              <div className="flex items-center gap-2">
                {filters.selectedBuildingSlug && (
                  <button
                    type="button"
                    onClick={() =>
                      setFilters((prev) => ({
                        ...prev,
                        selectedBuildingSlug: null,
                      }))
                    }
                    className="inline-flex items-center gap-1 rounded border border-sky-500/40 bg-sky-500/15 px-2 py-0.5 text-xs text-sky-200 transition hover:bg-sky-500/25"
                  >
                    Clear
                    <X className="h-3 w-3" />
                  </button>
                )}

                <SortControls
                  selectId="split-sort-select"
                  label="Sort:"
                  sortBy={filters.sortBy}
                  sortDirection={filters.sortDirection}
                  onSortChange={(sortBy, sortDirection) =>
                    setFilters((prev) => ({ ...prev, sortBy, sortDirection }))
                  }
                  compact
                />
              </div>
            </div>

            <div className="space-y-3 lg:max-h-[640px] lg:overflow-y-auto lg:pr-1">
              {filters.showBaseline && (
                <BaselineApartmentBanner
                  unit={baselineUnit}
                  building={baselineBuilding}
                  compact
                />
              )}

              {sortedUnits.length === 0 ? (
                <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-8 text-center">
                  <p className="text-sm font-medium text-slate-300">
                    {filters.selectedBuildingSlug
                      ? `No active units for ${buildingMap.get(filters.selectedBuildingSlug)?.name ?? "selected building"}.`
                      : "No units match your filter selection."}
                  </p>
                </div>
              ) : (
                sortedUnits.map((unit) => (
                  <UnitCard
                    key={unit.id}
                    unit={unit}
                    building={buildingsBySlug.get(unit.building_slug)}
                    baselineUnit={baselineUnit}
                    baselineBuilding={baselineBuilding}
                    onToggleFavorite={handleToggleFavorite}
                  />
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
