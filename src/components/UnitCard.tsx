"use client";

import {
  Calendar,
  ExternalLink,
  Maximize2,
  Sparkles,
} from "lucide-react";
import { getMunicipalityTheme } from "@/lib/colors";
import {
  getUnitPricePerSqFt,
  getUnitEstTotalWithFees,
} from "@/lib/pricing";
import type { Building, Unit } from "@/types/database";

interface UnitCardProps {
  unit: Unit;
  building?: Building;
}

export function isWithinAprilTargetWindow(dateStr: string | null): boolean {
  if (!dateStr) return false;
  return dateStr >= "2027-04-15" && dateStr <= "2027-04-30";
}

export function UnitCard({ unit, building }: UnitCardProps) {
  const inTargetWindow = isWithinAprilTargetWindow(unit.available_date);
  const pricePerSqFt = getUnitPricePerSqFt(unit);
  const estTotalWithFees = getUnitEstTotalWithFees(unit, building);
  const theme = getMunicipalityTheme(building?.city);

  return (
    <article
      className={`group flex flex-col justify-between rounded-xl border ${theme.borderSubtle} bg-slate-900/85 p-3.5 shadow-sm transition hover:${theme.border} hover:bg-slate-900`}
    >
      <div>
        {/* Top Header: Municipality Pill, April Badge & Direct Link */}
        <div className="flex items-center justify-between gap-1.5 pb-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${theme.badge}`}
            >
              {building?.city ?? "Westchester"}
            </span>

            {inTargetWindow && (
              <span className="inline-flex items-center gap-0.5 rounded border border-indigo-500/40 bg-indigo-500/20 px-1.5 py-0.5 text-[10px] font-medium text-indigo-200">
                <Sparkles className="h-2.5 w-2.5 text-indigo-400" />
                Apr 15–30
              </span>
            )}
          </div>

          <a
            href={unit.direct_url}
            target="_blank"
            rel="noopener noreferrer"
            title="Open portal listing"
            className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800/80 px-2 py-0.5 text-[11px] font-medium text-sky-300 transition hover:border-sky-500/50 hover:bg-sky-500/10 hover:text-white"
          >
            Listing
            <ExternalLink className="h-3 w-3" />
          </a>
        </div>

        {/* Building & Unit Identification */}
        <div className="mt-0.5">
          <div className="text-[11px] font-medium text-slate-400 truncate">
            {building?.name ?? unit.building_slug}
          </div>
          <div className="flex items-baseline gap-1.5">
            <h4 className="text-base font-bold text-white">
              Unit #{unit.unit_number}
            </h4>
            {unit.floorplan_name && (
              <span className="text-xs text-slate-400 truncate">
                ({unit.floorplan_name})
              </span>
            )}
          </div>
        </div>

        {/* Specs: Layout, SqFt & Availability */}
        <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-300">
          <span className="font-semibold text-white">{unit.layout}</span>
          <span className="text-slate-600">&bull;</span>
          <span className="inline-flex items-center gap-1 text-slate-300">
            <Maximize2 className="h-3 w-3 text-slate-400" />
            {unit.sqft ? `${unit.sqft.toLocaleString()} sq ft` : "Sqft TBD"}
          </span>
          {pricePerSqFt != null && (
            <span className="rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300">
              ${pricePerSqFt.toFixed(2)}/sf
            </span>
          )}
        </div>

        <div className="mt-1 flex items-center gap-1 text-[11px] text-slate-400">
          <Calendar className="h-3 w-3 text-sky-400" />
          <span>Avail:</span>
          <strong className="text-slate-200">
            {unit.available_date ?? "Immediate"}
          </strong>
        </div>
      </div>

      {/* Pricing & Fees Footer */}
      <div className="mt-3.5 border-t border-slate-800/80 pt-2.5">
        <div className="flex items-baseline justify-between gap-2">
          <div>
            <div className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
              Gross Rent
            </div>
            <div className="text-base font-bold text-white">
              {unit.rent_monthly
                ? `$${unit.rent_monthly.toLocaleString()}/mo`
                : "Call for Price"}
            </div>
          </div>

          {unit.net_effective_rent &&
            unit.net_effective_rent !== unit.rent_monthly && (
              <div className="text-right">
                <div className="text-[10px] text-emerald-400">Net Eff.</div>
                <div className="text-xs font-semibold text-emerald-300">
                  ${unit.net_effective_rent.toLocaleString()}/mo
                </div>
              </div>
            )}
        </div>

        {estTotalWithFees != null && (
          <div className="mt-1.5 flex items-center justify-between text-[11px]">
            <span className="text-slate-400">Est. Total w/ Fees:</span>
            <span className="font-semibold text-amber-200">
              ${Math.round(estTotalWithFees).toLocaleString()}/mo
            </span>
          </div>
        )}

        {unit.concession_notes && (
          <div
            className="mt-1.5 truncate text-[10px] text-emerald-300/90"
            title={unit.concession_notes}
          >
            🎁 {unit.concession_notes}
          </div>
        )}
      </div>
    </article>
  );
}
