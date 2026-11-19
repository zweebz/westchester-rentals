"use client";

import {
  Footprints,
  Home,
  MapPin,
  Maximize2,
  Pin,
  TrainFront,
} from "lucide-react";
import { getUnitEstTotalWithFees, getUnitPricePerSqFt } from "@/lib/pricing";
import type { Building, Unit } from "@/types/database";

interface BaselineApartmentBannerProps {
  unit: Unit;
  building: Building;
  compact?: boolean;
}

export function BaselineApartmentBanner({
  unit,
  building,
  compact = false,
}: BaselineApartmentBannerProps) {
  const pricePerSqFt = getUnitPricePerSqFt(unit);
  const estTotalWithFees = getUnitEstTotalWithFees(unit, building);
  const rentDisplay =
    unit.rent_monthly != null
      ? `$${unit.rent_monthly.toLocaleString("en-US", {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        })}/mo`
      : "—";

  const totalDisplay =
    estTotalWithFees != null
      ? `$${estTotalWithFees.toLocaleString("en-US", {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        })}/mo`
      : rentDisplay;

  return (
    <article
      aria-label="Current Apartment LIC Baseline Reference"
      className={`rounded-xl border border-cyan-500/40 bg-gradient-to-r from-cyan-950/50 via-slate-900/95 to-slate-900/90 shadow-lg shadow-cyan-950/20 ${
        compact ? "p-3.5" : "mb-5 p-4 sm:p-5"
      }`}
    >
      <div
        className={`flex flex-col gap-3 ${
          compact ? "" : "lg:flex-row lg:items-center lg:justify-between"
        }`}
      >
        {/* Left: Identity, Location & Badges */}
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1 rounded-md border border-cyan-400/50 bg-cyan-500/20 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-cyan-200">
              <Home className="h-3 w-3 text-cyan-300" />
              Current Apt (LIC Baseline)
            </span>
            <span className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800/80 px-1.5 py-0.5 text-[10px] font-medium text-slate-300">
              <Pin className="h-2.5 w-2.5 text-cyan-400" />
              Pinned Reference
            </span>
          </div>

          <div className="flex flex-wrap items-baseline gap-2">
            <h3
              className={`font-bold tracking-tight text-white ${
                compact ? "text-base" : "text-lg"
              }`}
            >
              {building.name}
            </h3>
            <span className="rounded border border-cyan-500/30 bg-cyan-950/60 px-2 py-0.5 text-xs font-semibold uppercase tracking-wider text-cyan-200">
              Unit {unit.unit_number}
            </span>
          </div>

          <p className="flex items-center gap-1.5 text-xs text-slate-400">
            <MapPin className="h-3.5 w-3.5 shrink-0 text-cyan-400/80" />
            <span className="truncate">{building.address}</span>
          </p>

          {/* Transit Commute Baselines */}
          <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
            {typeof building.commute_230_park_minutes === "number" && (
              <span
                title="Current NYC subway commute to 230 Park Ave via N/W/7/4/5"
                className="inline-flex items-center gap-1 rounded border border-blue-500/30 bg-blue-500/10 px-1.5 py-0.5 text-[10px] font-medium text-blue-300"
              >
                <TrainFront className="h-2.5 w-2.5 text-blue-400 shrink-0" />
                <span>230 Park: {building.commute_230_park_minutes}m</span>
              </span>
            )}
            {typeof building.commute_saks_minutes === "number" && (
              <span
                title="Current NYC subway commute to Saks Fifth Avenue via N/R/W/E/M"
                className="inline-flex items-center gap-1 rounded border border-purple-500/30 bg-purple-500/10 px-1.5 py-0.5 text-[10px] font-medium text-purple-300"
              >
                <TrainFront className="h-2.5 w-2.5 text-purple-400 shrink-0" />
                <span>Saks 5th Ave: {building.commute_saks_minutes}m</span>
              </span>
            )}
            <span
              title={`${building.station_walk_minutes ?? building.walk_time_minutes}m walk to ${building.station}`}
              className="inline-flex items-center gap-1 rounded border border-slate-700/80 bg-slate-800/60 px-1.5 py-0.5 text-[10px] font-medium text-slate-300"
            >
              <Footprints className="h-2.5 w-2.5 text-cyan-400 shrink-0" />
              <span>
                {building.station_walk_minutes ?? building.walk_time_minutes}m
                walk
              </span>
            </span>
          </div>
        </div>

        {/* Right: Baseline Metrics Grid */}
        <div
          className={`grid shrink-0 gap-2 ${
            compact
              ? "grid-cols-2 border-t border-cyan-500/20 pt-2.5"
              : "grid-cols-2 sm:grid-cols-4"
          }`}
        >
          <div className="rounded-lg border border-slate-800/90 bg-slate-950/75 px-3 py-2">
            <div className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
              Layout
            </div>
            <div className="mt-0.5 text-sm font-bold text-white">
              {unit.layout}
            </div>
            <div className="text-[10px] text-slate-500">Current Home</div>
          </div>

          <div className="rounded-lg border border-slate-800/90 bg-slate-950/75 px-3 py-2">
            <div className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
              Size
            </div>
            <div className="mt-0.5 inline-flex items-center gap-1 text-sm font-bold text-white">
              <Maximize2 className="h-3 w-3 text-cyan-400" />
              {unit.sqft ? `${unit.sqft.toLocaleString()} sf` : "—"}
            </div>
            <div className="text-[10px] text-slate-500">Baseline Area</div>
          </div>

          <div className="rounded-lg border border-slate-800/90 bg-slate-950/75 px-3 py-2">
            <div className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
              All-In Rent
            </div>
            <div className="mt-0.5 text-sm font-bold text-cyan-200">
              {totalDisplay}
            </div>
            <div className="text-[10px] text-slate-500">
              ${building.parking_monthly_fee ?? 0} park &bull; $
              {building.amenity_fee_annual ?? 0} fee
            </div>
          </div>

          <div className="rounded-lg border border-slate-800/90 bg-slate-950/75 px-3 py-2">
            <div className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
              Price / Sq Ft
            </div>
            <div className="mt-0.5 text-sm font-bold text-amber-300">
              {pricePerSqFt != null ? `$${pricePerSqFt.toFixed(2)}/sf` : "—"}
            </div>
            <div className="text-[10px] text-slate-500">
              Delta Benchmark
            </div>
          </div>
        </div>
      </div>
    </article>
  );
}
