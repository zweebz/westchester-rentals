"use client";

import { useMemo, useState } from "react";
import {
  CalendarClock,
  ChevronDown,
  ChevronUp,
  Minus,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { getPriceHistorySummary } from "@/lib/pricing";
import type { Unit } from "@/types/database";

interface PriceHistorySparklineProps {
  unit: Unit;
}

const SVG_WIDTH = 64;
const SVG_HEIGHT = 18;
const SVG_PAD_X = 2;
const SVG_PAD_Y = 3;

export function PriceHistorySparkline({ unit }: PriceHistorySparklineProps) {
  const [expanded, setExpanded] = useState(false);

  const summary = useMemo(() => getPriceHistorySummary(unit), [unit]);

  if (!summary) {
    return null;
  }

  const {
    entries,
    totalDelta,
    percentChange,
    daysOnMarket,
    availabilityChanged,
  } = summary;

  const hasTrend = entries.length >= 2;
  const isDrop = totalDelta < 0;
  const isIncrease = totalDelta > 0;

  const strokeColor = isDrop
    ? "#34d399"
    : isIncrease
    ? "#fb7185"
    : "#94a3b8";

  const deltaBadgeClass = isDrop
    ? "border-emerald-500/35 bg-emerald-500/15 text-emerald-300"
    : isIncrease
    ? "border-rose-500/35 bg-rose-500/15 text-rose-300"
    : "border-slate-700 bg-slate-800/80 text-slate-300";

  let polylinePoints = "";
  let lastPoint: { x: number; y: number } | null = null;

  if (hasTrend) {
    const rents = entries.map((e) => e.rent_monthly);
    const minRent = Math.min(...rents);
    const maxRent = Math.max(...rents);
    const rentSpan = maxRent - minRent;
    const innerWidth = SVG_WIDTH - SVG_PAD_X * 2;
    const innerHeight = SVG_HEIGHT - SVG_PAD_Y * 2;

    const coords = entries.map((entry, idx) => {
      const x =
        entries.length === 1
          ? SVG_WIDTH / 2
          : SVG_PAD_X + (idx / (entries.length - 1)) * innerWidth;
      const y =
        rentSpan === 0
          ? SVG_HEIGHT / 2
          : SVG_PAD_Y + ((maxRent - entry.rent_monthly) / rentSpan) * innerHeight;
      return {
        x: Number(x.toFixed(1)),
        y: Number(y.toFixed(1)),
      };
    });

    polylinePoints = coords.map((p) => `${p.x},${p.y}`).join(" ");
    lastPoint = coords[coords.length - 1] ?? null;
  }

  const formattedDelta = isDrop
    ? `-$${Math.abs(Math.round(totalDelta)).toLocaleString()} (${percentChange.toFixed(1)}%)`
    : isIncrease
    ? `+$${Math.round(totalDelta).toLocaleString()} (+${percentChange.toFixed(1)}%)`
    : "Stable";

  return (
    <div className="mt-2 rounded-lg border border-slate-800/80 bg-slate-950/50 px-2.5 py-1.5">
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <div className="flex items-center gap-1.5 min-w-0">
          {hasTrend && (
            <>
              <svg
                width={SVG_WIDTH}
                height={SVG_HEIGHT}
                viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
                aria-label="Unit rent trend sparkline"
                className="shrink-0 overflow-visible"
              >
                <polyline
                  fill="none"
                  stroke={strokeColor}
                  strokeWidth="1.75"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  points={polylinePoints}
                />
                {lastPoint && (
                  <circle
                    cx={lastPoint.x}
                    cy={lastPoint.y}
                    r="2"
                    fill={strokeColor}
                  />
                )}
              </svg>

              <span
                className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-semibold ${deltaBadgeClass}`}
              >
                {isDrop ? (
                  <TrendingDown className="h-2.5 w-2.5 shrink-0" />
                ) : isIncrease ? (
                  <TrendingUp className="h-2.5 w-2.5 shrink-0" />
                ) : (
                  <Minus className="h-2.5 w-2.5 shrink-0" />
                )}
                <span>{formattedDelta}</span>
              </span>
            </>
          )}

          {availabilityChanged && (
            <span className="inline-flex items-center gap-1 rounded border border-indigo-500/35 bg-indigo-500/15 px-1.5 py-0.5 text-[10px] font-medium text-indigo-300">
              <CalendarClock className="h-2.5 w-2.5 shrink-0" />
              Avail shifted
            </span>
          )}

          {daysOnMarket !== null && (
            <span className="text-[10px] text-slate-400">
              {daysOnMarket === 0 ? "New today" : `Tracked ${daysOnMarket}d`}
            </span>
          )}
        </div>

        {hasTrend && (
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="inline-flex items-center gap-0.5 text-[10px] font-medium text-sky-300 transition hover:text-sky-200"
          >
            <span>History ({entries.length})</span>
            {expanded ? (
              <ChevronUp className="h-3 w-3" />
            ) : (
              <ChevronDown className="h-3 w-3" />
            )}
          </button>
        )}
      </div>

      {expanded && hasTrend && (
        <div className="mt-2 space-y-1 border-t border-slate-800/80 pt-1.5">
          {[...entries].reverse().map((entry) => (
            <div
              key={`${entry.date}-${entry.rent_monthly}`}
              className="flex items-center justify-between gap-2 text-[10px] text-slate-300"
            >
              <span className="font-mono text-slate-400">{entry.date}</span>
              <div className="flex items-center gap-2 text-right">
                {entry.available_date && (
                  <span className="text-slate-400">
                    Avail {entry.available_date}
                  </span>
                )}
                {entry.net_effective_rent != null &&
                  entry.net_effective_rent !== entry.rent_monthly && (
                    <span className="text-emerald-400/90">
                      Net ${entry.net_effective_rent.toLocaleString()}/mo
                    </span>
                  )}
                <span className="font-semibold text-white">
                  ${entry.rent_monthly.toLocaleString()}/mo
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
