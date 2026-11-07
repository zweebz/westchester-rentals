"use client";

import {
  Calendar,
  DollarSign,
  ExternalLink,
  Maximize2,
  Sparkles,
} from "lucide-react";
import { DualEvaluationWidget } from "@/components/DualEvaluationWidget";
import {
  getUnitPricePerSqFt,
  getUnitEstTotalWithFees,
} from "@/lib/pricing";
import type {
  Building,
  ReviewerEvaluation,
  ReviewerKey,
  Unit,
} from "@/types/database";

interface UnitCardProps {
  unit: Unit;
  building?: Building;
  onSaveEvaluation: (
    unitId: string,
    reviewer: ReviewerKey,
    evaluation: ReviewerEvaluation
  ) => Promise<void> | void;
}

export function isWithinAprilTargetWindow(dateStr: string | null): boolean {
  if (!dateStr) return false;
  return dateStr >= "2027-04-15" && dateStr <= "2027-04-30";
}

export function UnitCard({ unit, building, onSaveEvaluation }: UnitCardProps) {
  const inTargetWindow = isWithinAprilTargetWindow(unit.available_date);
  const pricePerSqFt = getUnitPricePerSqFt(unit);
  const estTotalWithFees = getUnitEstTotalWithFees(unit, building);

  return (
    <article className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 shadow-md transition hover:border-slate-700">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-md bg-sky-500/15 px-2.5 py-0.5 text-xs font-semibold text-sky-300">
              {building?.name ?? unit.building_slug}
            </span>
            <h3 className="text-lg font-bold text-white">
              Unit #{unit.unit_number}
            </h3>
            {unit.floorplan_name && (
              <span className="text-xs text-slate-400">
                ({unit.floorplan_name})
              </span>
            )}
            {inTargetWindow && (
              <span className="inline-flex items-center gap-1 rounded-full border border-indigo-500/40 bg-indigo-500/15 px-2.5 py-0.5 text-xs font-medium text-indigo-200">
                <Sparkles className="h-3 w-3 text-indigo-400" />
                Apr 15–30 Window Match
              </span>
            )}
          </div>

          <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-slate-300">
            <span className="font-semibold text-white">{unit.layout}</span>
            <span className="inline-flex items-center gap-1">
              <Maximize2 className="h-3.5 w-3.5 text-slate-400" />
              {unit.sqft ? `${unit.sqft.toLocaleString()} sq ft` : "Sqft TBD"}
              {pricePerSqFt != null && (
                <span className="font-medium text-sky-400">
                  (${pricePerSqFt.toFixed(2)}/sq ft)
                </span>
              )}
            </span>
            <span className="inline-flex items-center gap-1">
              <Calendar className="h-3.5 w-3.5 text-sky-400" />
              Available:{" "}
              <strong className="text-white">
                {unit.available_date ?? "Immediate / Inquiry"}
              </strong>
            </span>
          </div>
        </div>

        {/* Pricing Breakdown */}
        <div className="flex flex-wrap items-center gap-4 rounded-xl border border-slate-800 bg-slate-950/80 px-4 py-2.5">
          <div>
            <div className="text-[11px] text-slate-400">Gross Rent</div>
            <div className="text-base font-bold text-white">
              {unit.rent_monthly
                ? `$${unit.rent_monthly.toLocaleString()}/mo`
                : "Inquire"}
            </div>
            {pricePerSqFt != null ? (
              <div className="text-[11px] font-semibold text-sky-400">
                ${pricePerSqFt.toFixed(2)} / sq ft
              </div>
            ) : (
              <div className="text-[11px] text-slate-500">Sqft pricing N/A</div>
            )}
          </div>

          {unit.net_effective_rent &&
            unit.net_effective_rent !== unit.rent_monthly && (
              <div className="border-l border-slate-800 pl-4">
                <div className="text-[11px] text-emerald-400">Net Effective</div>
                <div className="text-base font-bold text-emerald-300">
                  ${unit.net_effective_rent.toLocaleString()}/mo
                </div>
              </div>
            )}

          {estTotalWithFees != null ? (
            <div className="border-l border-slate-800 pl-4">
              <div className="flex items-center gap-0.5 text-[11px] text-slate-400">
                <DollarSign className="h-3 w-3 text-amber-400" />
                Est. Total w/ Fees
              </div>
              <div className="text-sm font-semibold text-amber-200">
                ${Math.round(estTotalWithFees).toLocaleString()}/mo
              </div>
              <div className="text-[10px] text-slate-500">
                incl. parking &amp; amenities
              </div>
            </div>
          ) : (
            <div className="border-l border-slate-800 pl-4">
              <div className="flex items-center gap-0.5 text-[11px] text-slate-400">
                <DollarSign className="h-3 w-3 text-amber-400" />
                Est. Total w/ Fees
              </div>
              <div className="text-sm font-semibold text-slate-400">
                Inquire
              </div>
            </div>
          )}

          <a
            href={unit.direct_url}
            target="_blank"
            rel="noopener noreferrer"
            className="ml-2 inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-sky-300 transition hover:border-sky-500/50 hover:text-white"
          >
            Listing
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      </div>

      {unit.concession_notes && (
        <p className="mt-2.5 text-xs text-emerald-300/90">
          Concession: {unit.concession_notes}
        </p>
      )}

      <DualEvaluationWidget unit={unit} onSaveEvaluation={onSaveEvaluation} />
    </article>
  );
}

