"use client";

import Link from "next/link";
import {
  AlertTriangle,
  Calendar,
  Clock,
  ExternalLink,
  Footprints,
  Home,
  Maximize2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Star,
  TrainFront,
} from "lucide-react";
import { FavoriteStarButton } from "@/components/FavoriteStarButton";
import { PriceHistorySparkline } from "@/components/PriceHistorySparkline";
import { getMunicipalityTheme } from "@/lib/colors";
import {
  compareToBaseline,
  getUnitPricePerSqFt,
  getUnitEstTotalWithFees,
} from "@/lib/pricing";
import { calculateReviewerTotal } from "@/lib/scoring";
import type { Building, Unit } from "@/types/database";

interface UnitCardProps {
  unit: Unit;
  building?: Building;
  baselineUnit?: Unit | null;
  baselineBuilding?: Building | null;
  googleRating?: number | null;
  googleReviewCount?: number | null;
  googleMapsUrl?: string | null;
  onToggleFavorite?: (slug: string) => void;
}

export function isWithinAprilTargetWindow(dateStr: string | null): boolean {
  if (!dateStr) return false;
  return dateStr >= "2027-04-15" && dateStr <= "2027-04-30";
}

export function UnitCard({
  unit,
  building,
  baselineUnit,
  baselineBuilding,
  googleRating: googleRatingProp,
  googleReviewCount: googleReviewCountProp,
  googleMapsUrl: googleMapsUrlProp,
  onToggleFavorite,
}: UnitCardProps) {
  const rating = googleRatingProp ?? building?.google_rating ?? null;
  const reviewCount = googleReviewCountProp ?? building?.google_review_count ?? null;
  const mapsUrl = googleMapsUrlProp ?? building?.google_maps_url ?? null;
  const hasGoogleReviews =
    typeof rating === "number" && !isNaN(rating) && rating > 0;

  const inTargetWindow = isWithinAprilTargetWindow(unit.available_date);
  const pricePerSqFt = getUnitPricePerSqFt(unit);
  const estTotalWithFees = getUnitEstTotalWithFees(unit, building);
  const baselineComparison =
    !unit.is_baseline && baselineUnit
      ? compareToBaseline(unit, building, baselineUnit, baselineBuilding)
      : null;
  const theme = getMunicipalityTheme(building?.city);

  const commute230Park =
    typeof building?.commute_230_park_minutes === "number"
      ? building.commute_230_park_minutes
      : null;
  const commuteSaks =
    typeof building?.commute_saks_minutes === "number"
      ? building.commute_saks_minutes
      : null;
  const stationWalk =
    typeof building?.station_walk_minutes === "number"
      ? building.station_walk_minutes
      : typeof building?.walk_time_minutes === "number"
      ? building.walk_time_minutes
      : null;
  const stationMeters =
    typeof building?.station_walk_meters === "number"
      ? building.station_walk_meters
      : null;

  const dualEval = unit.dualEvaluation;
  const isVetoed = Boolean(dualEval?.vetoTriggered);
  const isConsensusReady =
    !isVetoed &&
    dualEval?.status === "consensus_ready" &&
    dualEval.compositeScore != null;
  const isSingleCompleted = !isVetoed && dualEval?.status === "single_completed";

  const singleScore = isSingleCompleted
    ? calculateReviewerTotal(dualEval.reviewer1) ||
      calculateReviewerTotal(dualEval.reviewer2)
    : null;

  return (
    <article
      className={`group flex flex-col justify-between rounded-xl border ${
        isVetoed
          ? "border-rose-900/60 bg-rose-950/20"
          : isConsensusReady && dualEval.tier === "Top Contender"
          ? "border-emerald-500/40 bg-slate-900/90 shadow-emerald-950/20 shadow-lg"
          : `${theme.borderSubtle} bg-slate-900/85`
      } p-3.5 shadow-sm transition hover:${theme.border} hover:bg-slate-900`}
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

          <div className="flex items-center gap-1.5 shrink-0">
            {onToggleFavorite && (
              <FavoriteStarButton
                isFavorite={Boolean(building?.is_favorite)}
                buildingName={building?.name ?? unit.building_slug}
                onToggle={() => onToggleFavorite(unit.building_slug)}
                size="sm"
              />
            )}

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
        </div>

        {/* Building & Unit Identification (Flipped Hierarchy) */}
        <div className="flex flex-col mt-0.5">
          <h3 className="text-lg font-bold text-white tracking-tight group-hover:text-emerald-400 transition-colors truncate">
            {building?.name || unit.building_slug}
          </h3>
          <div className="flex items-center justify-between gap-1.5 mt-0.5">
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-xs font-semibold uppercase tracking-wider px-2 py-0.5 rounded bg-zinc-800 text-zinc-300 border border-zinc-700/60 shrink-0">
                Unit {unit.unit_number}
              </span>
              {unit.floorplan_name && (
                <span className="text-xs text-zinc-400 truncate">
                  ({unit.floorplan_name})
                </span>
              )}
            </div>

            {hasGoogleReviews && (
              mapsUrl ? (
                <a
                  href={mapsUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={(e) => e.stopPropagation()}
                  title={`Open Google Maps reviews for ${building?.name ?? "building"} (${rating.toFixed(1)} stars, ${reviewCount ?? 0} reviews)`}
                  className="inline-flex items-center gap-1 rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[11px] font-semibold text-amber-300 transition hover:border-amber-400/60 hover:bg-amber-500/20 hover:text-amber-200 shrink-0"
                >
                  <Star className="h-3 w-3 fill-amber-400 text-amber-400 shrink-0" />
                  <span>{rating.toFixed(1)}</span>
                  {reviewCount != null && reviewCount > 0 && (
                    <span className="font-normal text-amber-400/70">
                      ({reviewCount.toLocaleString()})
                    </span>
                  )}
                </a>
              ) : (
                <span
                  title={`Google Maps reviews: ${rating.toFixed(1)} stars`}
                  className="inline-flex items-center gap-1 rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[11px] font-semibold text-amber-300 shrink-0"
                >
                  <Star className="h-3 w-3 fill-amber-400 text-amber-400 shrink-0" />
                  <span>{rating.toFixed(1)}</span>
                  {reviewCount != null && reviewCount > 0 && (
                    <span className="font-normal text-amber-400/70">
                      ({reviewCount.toLocaleString()})
                    </span>
                  )}
                </span>
              )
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

        {/* Commute & Transit Proximity Badges */}
        {(commute230Park != null || commuteSaks != null || stationWalk != null) && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {commute230Park != null && (
              <span
                title={`Google Routes: Morning transit commute to 230 Park Ave S takes ~${commute230Park} min (departing 8:00 AM weekday)`}
                className="inline-flex items-center gap-1 rounded border border-blue-500/30 bg-blue-500/10 px-1.5 py-0.5 text-[10px] font-medium text-blue-300"
              >
                <TrainFront className="h-2.5 w-2.5 text-blue-400 shrink-0" />
                <span>230 Park: {commute230Park}m</span>
              </span>
            )}

            {commuteSaks != null && (
              <span
                title={`Google Routes: Morning transit commute to Saks Fifth Avenue (611 5th Ave) takes ~${commuteSaks} min (departing 8:00 AM weekday)`}
                className="inline-flex items-center gap-1 rounded border border-purple-500/30 bg-purple-500/10 px-1.5 py-0.5 text-[10px] font-medium text-purple-300"
              >
                <TrainFront className="h-2.5 w-2.5 text-purple-400 shrink-0" />
                <span>Saks 5th Ave: {commuteSaks}m</span>
              </span>
            )}

            {stationWalk != null && (
              <span
                title={
                  building?.station
                    ? `${stationWalk}m walk to ${building.station} station${
                        stationMeters ? ` (${stationMeters}m)` : ""
                      }`
                    : `${stationWalk}m walk to station`
                }
                className="inline-flex items-center gap-1 rounded border border-slate-700/80 bg-slate-800/60 px-1.5 py-0.5 text-[10px] font-medium text-slate-300"
              >
                <Footprints className="h-2.5 w-2.5 text-sky-400 shrink-0" />
                <span>{stationWalk}m walk</span>
              </span>
            )}
          </div>
        )}

        {/* Evaluation Scorecard Pill & Consensus Status */}
        <div className="mt-3">
          {isVetoed ? (
            <div className="rounded-lg border border-rose-500/40 bg-rose-950/40 p-2 text-xs">
              <div className="flex items-center gap-1.5 font-semibold text-rose-300">
                <AlertTriangle className="h-3.5 w-3.5 text-rose-400 shrink-0" />
                <span>Disqualified (Veto Tripped)</span>
              </div>
              {dualEval?.vetoReason && (
                <p className="mt-1 text-[11px] text-rose-200/80 line-clamp-1" title={dualEval.vetoReason}>
                  {dualEval.vetoReason}
                </p>
              )}
            </div>
          ) : isConsensusReady ? (
            <div
              className={`rounded-lg border p-2 text-xs ${
                dualEval.tier === "Top Contender"
                  ? "border-emerald-500/40 bg-emerald-950/30 text-emerald-200"
                  : dualEval.tier === "Solid Backup"
                  ? "border-sky-500/40 bg-sky-950/30 text-sky-200"
                  : dualEval.tier === "Split Decision"
                  ? "border-amber-500/40 bg-amber-950/30 text-amber-200"
                  : "border-slate-700 bg-slate-900/60 text-slate-300"
              }`}
            >
              <div className="flex items-center justify-between gap-1.5">
                <span className="inline-flex items-center gap-1 font-semibold">
                  {dualEval.tier === "Top Contender" && (
                    <Star className="h-3.5 w-3.5 fill-emerald-400 text-emerald-400" />
                  )}
                  {dualEval.tier === "Solid Backup" && (
                    <ShieldCheck className="h-3.5 w-3.5 text-sky-400" />
                  )}
                  {dualEval.tier === "Split Decision" && (
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                  )}
                  {dualEval.tier}
                </span>

                <span className="font-mono font-bold text-sm">
                  {dualEval.compositeScore?.toFixed(1)}/100
                </span>
              </div>

              <div className="mt-1 flex items-center justify-between text-[11px] text-slate-400">
                <span>Mutual Consensus</span>
                <span
                  className={`font-medium ${
                    (dualEval.divergenceDelta ?? 0) <= 8
                      ? "text-emerald-400"
                      : "text-amber-400"
                  }`}
                >
                  Δ {dualEval.divergenceDelta?.toFixed(1)} pts
                </span>
              </div>
            </div>
          ) : isSingleCompleted ? (
            <div className="rounded-lg border border-indigo-500/30 bg-indigo-950/25 p-2 text-xs">
              <div className="flex items-center justify-between gap-1 text-indigo-200">
                <span className="inline-flex items-center gap-1 font-medium">
                  <Clock className="h-3.5 w-3.5 text-indigo-400" />
                  {dualEval.pendingReviewer === "Ima" ? "Zach" : "Ima"} Scored (
                  {singleScore}/100)
                </span>
              </div>
              <p className="mt-0.5 text-[11px] text-indigo-300/80">
                Awaiting {dualEval.pendingReviewer}&apos;s Walkthrough
              </p>
            </div>
          ) : (
            <div className="rounded-lg border border-slate-800 bg-slate-950/40 p-2 text-xs text-slate-400">
              <div className="flex items-center justify-between">
                <span>Tour Scorecard</span>
                <span className="text-[10px] text-slate-500">Unrated</span>
              </div>
            </div>
          )}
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
              {typeof unit.rent_monthly === "number" && unit.rent_monthly > 0
                ? `$${unit.rent_monthly.toLocaleString()}/mo`
                : "—"}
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

        {/* Comparison Delta Pills vs. Current Apt (Shanti Tower 3F Baseline) */}
        {baselineComparison &&
          (baselineComparison.rentDelta != null ||
            baselineComparison.sqftDelta != null ||
            baselineComparison.ppsfDelta != null ||
            baselineComparison.commute230ParkDelta != null ||
            baselineComparison.commuteSaksDelta != null) && (
            <div className="mt-2.5 rounded-lg border border-cyan-500/20 bg-cyan-950/20 px-2 py-1.5">
              <div className="mb-1 flex items-center gap-1 text-[9px] font-semibold uppercase tracking-wider text-cyan-300/80">
                <Home className="h-2.5 w-2.5 text-cyan-400" />
                <span>vs. Current Apt (LIC 3F)</span>
              </div>
              <div className="flex flex-wrap items-center gap-1">
                {baselineComparison.rentDelta != null && (
                  <span
                    title={`Est. total w/ fees delta vs. Shanti Tower 3F ($3,451.26/mo): ${
                      baselineComparison.rentDelta >= 0 ? "+" : "-"
                    }$${Math.abs(baselineComparison.rentDelta).toLocaleString(
                      "en-US",
                      {
                        minimumFractionDigits: 2,
                        maximumFractionDigits: 2,
                      }
                    )}/mo`}
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                      baselineComparison.rentDelta <= 0
                        ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-300"
                        : "border-amber-500/35 bg-amber-500/15 text-amber-200"
                    }`}
                  >
                    {baselineComparison.rentDelta >= 0 ? "+" : "-"}$
                    {Math.abs(
                      Math.round(baselineComparison.rentDelta)
                    ).toLocaleString()}
                    /mo
                  </span>
                )}

                {baselineComparison.sqftDelta != null && (
                  <span
                    title={`Space delta vs. 660 sq ft baseline${
                      baselineComparison.sqftPctGain != null
                        ? ` (${baselineComparison.sqftPctGain >= 0 ? "+" : ""}${baselineComparison.sqftPctGain}%)`
                        : ""
                    }`}
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                      baselineComparison.sqftDelta >= 0
                        ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-300"
                        : "border-rose-500/35 bg-rose-500/15 text-rose-300"
                    }`}
                  >
                    {baselineComparison.sqftDelta >= 0 ? "+" : ""}
                    {baselineComparison.sqftDelta.toLocaleString()} sq ft
                    {baselineComparison.sqftPctGain != null && (
                      <span className="ml-0.5 opacity-80">
                        ({baselineComparison.sqftPctGain >= 0 ? "+" : ""}
                        {baselineComparison.sqftPctGain}%)
                      </span>
                    )}
                  </span>
                )}

                {baselineComparison.ppsfDelta != null && (
                  <span
                    title="Price per sq ft difference vs. $5.23/sq ft baseline"
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                      baselineComparison.ppsfDelta <= 0
                        ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-300"
                        : "border-rose-500/35 bg-rose-500/15 text-rose-300"
                    }`}
                  >
                    {baselineComparison.ppsfDelta >= 0 ? "+" : "-"}$
                    {Math.abs(baselineComparison.ppsfDelta).toFixed(2)}/sf
                  </span>
                )}

                {baselineComparison.commute230ParkDelta != null && (
                  <span
                    title="Commute to 230 Park Ave vs. 18m LIC baseline"
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                      baselineComparison.commute230ParkDelta <= 0
                        ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-300"
                        : "border-slate-700 bg-slate-800/70 text-slate-300"
                    }`}
                  >
                    230 Park{" "}
                    {baselineComparison.commute230ParkDelta >= 0 ? "+" : ""}
                    {baselineComparison.commute230ParkDelta}m
                  </span>
                )}

                {baselineComparison.commuteSaksDelta != null && (
                  <span
                    title="Commute to Saks Fifth Ave vs. 20m LIC baseline"
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                      baselineComparison.commuteSaksDelta <= 0
                        ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-300"
                        : "border-slate-700 bg-slate-800/70 text-slate-300"
                    }`}
                  >
                    Saks {baselineComparison.commuteSaksDelta >= 0 ? "+" : ""}
                    {baselineComparison.commuteSaksDelta}m
                  </span>
                )}
              </div>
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

        <PriceHistorySparkline unit={unit} />

        {/* Dedicated Mobile Tour Walkthrough Action Button */}
        <div className="mt-3">
          <Link
            href={`/tour?unitId=${encodeURIComponent(unit.id)}`}
            className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/90 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-sky-500/60 hover:bg-sky-600/20 hover:text-white"
          >
            <SlidersHorizontal className="h-3.5 w-3.5 text-sky-400" />
            {isConsensusReady
              ? "View Tour Scorecard"
              : isSingleCompleted
              ? "Complete Tour Review"
              : "Launch Tour Walkthrough"}
          </Link>
        </div>
      </div>
    </article>
  );
}
