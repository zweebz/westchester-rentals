"use client";

import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { getDefaultSortDirection, SORT_OPTIONS } from "@/lib/pricing";
import type { SortDirection, UnitSortOption } from "@/types/database";

interface SortControlsProps {
  selectId: string;
  label: string;
  sortBy: UnitSortOption;
  sortDirection: SortDirection;
  onSortChange: (sortBy: UnitSortOption, sortDirection: SortDirection) => void;
  compact?: boolean;
}

/**
 * Shared category selector and ascending/descending direction toggle button.
 */
export function SortControls({
  selectId,
  label,
  sortBy,
  sortDirection,
  onSortChange,
  compact = false,
}: SortControlsProps) {
  const isAsc = sortDirection === "asc";
  const directionLabel = isAsc ? "Ascending" : "Descending";

  return (
    <div className="flex items-center gap-2">
      <label
        htmlFor={selectId}
        className={`flex items-center gap-1.5 text-xs ${
          compact ? "text-slate-400" : "font-medium text-slate-400"
        }`}
      >
        <ArrowUpDown className="h-3.5 w-3.5 text-sky-400" />
        {label}
      </label>

      <div className="flex items-center gap-1.5">
        <select
          id={selectId}
          value={sortBy}
          onChange={(e) => {
            const nextSort = e.target.value as UnitSortOption;
            onSortChange(nextSort, getDefaultSortDirection(nextSort));
          }}
          className={`rounded-lg border border-slate-700 bg-slate-800/90 text-xs font-medium text-slate-200 shadow-sm transition hover:border-slate-600 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500 ${
            compact ? "px-2.5 py-1" : "px-3 py-1.5"
          }`}
        >
          {SORT_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>

        <button
          type="button"
          onClick={() => onSortChange(sortBy, isAsc ? "desc" : "asc")}
          aria-label={directionLabel}
          title={`${directionLabel} (click to switch to ${
            isAsc ? "descending" : "ascending"
          })`}
          className={`inline-flex items-center justify-center rounded-lg border border-slate-700 bg-slate-800/90 text-slate-200 shadow-sm transition hover:border-slate-600 hover:bg-slate-800 hover:text-sky-300 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500 ${
            compact ? "px-2 py-1" : "px-2.5 py-1.5"
          }`}
        >
          {isAsc ? (
            <ArrowUp className="h-3.5 w-3.5 text-sky-400" />
          ) : (
            <ArrowDown className="h-3.5 w-3.5 text-sky-400" />
          )}
        </button>
      </div>
    </div>
  );
}
