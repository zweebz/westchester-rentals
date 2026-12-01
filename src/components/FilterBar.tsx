"use client";

import { useState } from "react";
import {
  Building2,
  CalendarCheck2,
  ChevronDown,
  ChevronUp,
  Footprints,
  Home,
  MapPin,
  RotateCcw,
  SlidersHorizontal,
  Star,
  TrainFront,
} from "lucide-react";
import { SortControls } from "@/components/SortControls";
import { getMunicipalityTheme } from "@/lib/colors";
import {
  DEFAULT_MAX_WALK_MINUTES,
  type Building,
  type FilterState,
  type MetroNorthLine,
  type WestchesterCity,
} from "@/types/database";

const ALL_CITIES: WestchesterCity[] = [
  "New Rochelle",
  "White Plains",
  "Yonkers",
  "Port Chester",
  "Mount Vernon",
  "Mamaroneck",
  "Harrison",
  "Pelham",
];

const METRO_NORTH_LINES: Array<MetroNorthLine | "ALL"> = [
  "ALL",
  "New Haven Line",
  "Harlem Line",
  "Hudson Line",
];

interface FilterBarProps {
  filters: FilterState;
  onChange: (next: FilterState) => void;
  buildings: Building[];
  unitCountsByBuilding: Record<string, number>;
  totalBuildings: number;
  filteredBuildingsCount: number;
  totalUnits: number;
  filteredUnitsCount: number;
}

export function FilterBar({
  filters,
  onChange,
  buildings,
  unitCountsByBuilding,
  totalBuildings,
  filteredBuildingsCount,
  totalUnits,
  filteredUnitsCount,
}: FilterBarProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const activeFilterCount =
    filters.cities.length +
    filters.buildingSlugs.length +
    (filters.line !== "ALL" ? 1 : 0) +
    (filters.maxWalkMinutes < DEFAULT_MAX_WALK_MINUTES ? 1 : 0) +
    (filters.aprilWindowOnly ? 1 : 0) +
    (filters.favoritesOnly ? 1 : 0) +
    (!filters.showBaseline ? 1 : 0);

  const toggleCity = (city: WestchesterCity) => {
    const exists = filters.cities.includes(city);
    const nextCities = exists
      ? filters.cities.filter((c) => c !== city)
      : [...filters.cities, city];

    let nextBuildingSlugs = filters.buildingSlugs;
    let nextSelectedBuildingSlug = filters.selectedBuildingSlug;

    if (nextCities.length > 0) {
      const allowedSlugs = new Set(
        buildings
          .filter(
            (b) => !b.is_baseline && (nextCities as string[]).includes(b.city)
          )
          .map((b) => b.slug)
      );
      nextBuildingSlugs = filters.buildingSlugs.filter((slug) =>
        allowedSlugs.has(slug)
      );
      if (
        nextSelectedBuildingSlug &&
        !allowedSlugs.has(nextSelectedBuildingSlug)
      ) {
        nextSelectedBuildingSlug = null;
      }
    }

    onChange({
      ...filters,
      cities: nextCities,
      buildingSlugs: nextBuildingSlugs,
      selectedBuildingSlug: nextSelectedBuildingSlug,
    });
  };

  const toggleBuilding = (slug: string) => {
    const exists = filters.buildingSlugs.includes(slug);
    const nextSlugs = exists
      ? filters.buildingSlugs.filter((s) => s !== slug)
      : [...filters.buildingSlugs, slug];
    onChange({ ...filters, buildingSlugs: nextSlugs });
  };

  const sortedBuildings = [...buildings]
    .filter((b) => {
      if (b.is_baseline) return false;
      if (filters.cities.length > 0) {
        return (filters.cities as string[]).includes(b.city);
      }
      return true;
    })
    .sort((a, b) => a.name.localeCompare(b.name));

  const resetFilters = () => {
    onChange({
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
  };

  return (
    <section className="mb-6 rounded-2xl border border-slate-800 bg-slate-900/75 p-4 shadow-lg backdrop-blur sm:mb-8 sm:p-6">
      <div
        className={`flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between ${
          mobileOpen ? "mb-5 border-b border-slate-800/80 pb-4" : "lg:mb-5 lg:border-b lg:border-slate-800/80 lg:pb-4"
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 sm:justify-start sm:gap-3">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
              Filters
            </h2>
            <span className="rounded-full border border-slate-700 bg-slate-800/80 px-2.5 py-0.5 text-xs text-slate-300">
              <strong className="text-white">{filteredUnitsCount}</strong>/
              {totalUnits} units &bull;{" "}
              <strong className="text-white">{filteredBuildingsCount}</strong>/
              {totalBuildings} bldgs
            </span>
          </div>

          {/* Mobile Expand/Collapse Filters Toggle */}
          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-expanded={mobileOpen}
            className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-1.5 text-xs font-semibold text-sky-200 transition hover:bg-sky-500/25 lg:hidden cursor-pointer"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            <span>
              {mobileOpen ? "Hide" : "Filter"}
              {activeFilterCount > 0 ? ` (${activeFilterCount})` : ""}
            </span>
            {mobileOpen ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 sm:justify-end sm:gap-3">
          {/* Sort By Category + Direction Toggle */}
          <SortControls
            selectId="sort-by-select"
            label="Sort:"
            sortBy={filters.sortBy}
            sortDirection={filters.sortDirection}
            onSortChange={(sortBy, sortDirection) =>
              onChange({ ...filters, sortBy, sortDirection })
            }
          />

          <button
            type="button"
            onClick={resetFilters}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/70 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:border-slate-600 hover:bg-slate-800 hover:text-white cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset
          </button>
        </div>
      </div>

      <div
        className={`${
          mobileOpen ? "grid" : "hidden lg:grid"
        } gap-5 sm:gap-6 lg:grid-cols-12`}
      >
        {/* Westchester Cities Multi-Select */}
        <div className="lg:col-span-5">
          <label className="mb-2 flex items-center gap-1.5 text-xs font-medium text-slate-400">
            <MapPin className="h-3.5 w-3.5 text-sky-400" />
            Westchester Municipalities (Multi-Select)
          </label>
          <div className="flex flex-wrap gap-2">
            {ALL_CITIES.map((city) => {
              const active = filters.cities.includes(city);
              const theme = getMunicipalityTheme(city);
              return (
                <button
                  key={city}
                  type="button"
                  onClick={() => toggleCity(city)}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? theme.filterActive
                      : "border-slate-800 bg-slate-950/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                  }`}
                >
                  {city}
                </button>
              );
            })}
          </div>
        </div>

        {/* Metro-North Line Filter */}
        <div className="lg:col-span-4">
          <label className="mb-2 flex items-center gap-1.5 text-xs font-medium text-slate-400">
            <TrainFront className="h-3.5 w-3.5 text-emerald-400" />
            Metro-North Corridor
          </label>
          <div className="flex flex-wrap gap-2">
            {METRO_NORTH_LINES.map((lineOption) => {
              const active = filters.line === lineOption;
              return (
                <button
                  key={lineOption}
                  type="button"
                  onClick={() => onChange({ ...filters, line: lineOption })}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "border-emerald-500/60 bg-emerald-500/20 text-emerald-200 shadow-sm"
                      : "border-slate-800 bg-slate-950/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                  }`}
                >
                  {lineOption === "ALL" ? "All Lines" : lineOption}
                </button>
              );
            })}
          </div>
        </div>

        {/* Walk Time Slider & Toggles */}
        <div className="flex flex-col justify-between gap-4 lg:col-span-3">
          <div>
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="flex items-center gap-1.5 font-medium text-slate-400">
                <Footprints className="h-3.5 w-3.5 text-amber-400" />
                Max Station Walk
              </span>
              <span className="font-semibold text-amber-300">
                &le; {filters.maxWalkMinutes} min
              </span>
            </div>
            <input
              type="range"
              min={1}
              max={DEFAULT_MAX_WALK_MINUTES}
              step={1}
              value={filters.maxWalkMinutes}
              onChange={(e) =>
                onChange({
                  ...filters,
                  maxWalkMinutes: Number(e.target.value),
                })
              }
              className="h-2 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-amber-400"
            />
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3 lg:flex lg:flex-wrap">
            <button
              type="button"
              onClick={() =>
                onChange({
                  ...filters,
                  aprilWindowOnly: !filters.aprilWindowOnly,
                })
              }
              className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition ${
                filters.aprilWindowOnly
                  ? "border-indigo-500/60 bg-indigo-500/20 text-indigo-200"
                  : "border-slate-800 bg-slate-950/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
              }`}
            >
              <CalendarCheck2 className="h-3.5 w-3.5" />
              Apr 15–30 Target
            </button>

            <button
              type="button"
              onClick={() =>
                onChange({
                  ...filters,
                  favoritesOnly: !filters.favoritesOnly,
                })
              }
              aria-pressed={filters.favoritesOnly}
              className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition ${
                filters.favoritesOnly
                  ? "border-amber-500/60 bg-amber-500/20 text-amber-200"
                  : "border-slate-800 bg-slate-950/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
              }`}
            >
              <Star
                className={`h-3.5 w-3.5 ${
                  filters.favoritesOnly ? "fill-amber-400 text-amber-400" : ""
                }`}
              />
              Show Favorites
            </button>

            <button
              type="button"
              onClick={() =>
                onChange({
                  ...filters,
                  showBaseline: !filters.showBaseline,
                })
              }
              aria-pressed={filters.showBaseline}
              className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition ${
                filters.showBaseline
                  ? "border-cyan-500/60 bg-cyan-500/20 text-cyan-200"
                  : "border-slate-800 bg-slate-950/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
              }`}
            >
              <Home
                className={`h-3.5 w-3.5 ${
                  filters.showBaseline ? "text-cyan-300" : ""
                }`}
              />
              Show Current Apt Baseline
            </button>
          </div>
        </div>

        {/* Building Name Multi-Select */}
        <div className="border-t border-slate-800/80 pt-5 lg:col-span-12">
          <label className="mb-2 flex items-center gap-1.5 text-xs font-medium text-slate-400">
            <Building2 className="h-3.5 w-3.5 text-sky-400" />
            Building Name (Multi-Select)
          </label>
          <div className="flex flex-wrap gap-2">
            {sortedBuildings.length === 0 ? (
              <span className="text-xs italic text-slate-500">
                No tracked buildings in the selected{" "}
                {filters.cities.length === 1
                  ? "municipality"
                  : "municipalities"}
                .
              </span>
            ) : (
              sortedBuildings.map((building) => {
                const active = filters.buildingSlugs.includes(building.slug);
                const theme = getMunicipalityTheme(building.city);
                const unitCount = unitCountsByBuilding[building.slug] ?? 0;
                return (
                  <button
                    key={building.slug}
                    type="button"
                    onClick={() => toggleBuilding(building.slug)}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                      active
                        ? theme.filterActive
                        : "border-slate-800 bg-slate-950/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                    }`}
                  >
                    {building.name} ({unitCount})
                  </button>
                );
              })
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

