"use client";

import { Building2 } from "lucide-react";
import { BuildingCard } from "@/components/BuildingCard";
import type { Building, Unit } from "@/types/database";

interface BuildingGridProps {
  buildings: Building[];
  units: Unit[];
  selectedBuildingSlug: string | null;
  onSelectBuilding: (slug: string | null) => void;
  onToggleFavorite?: (slug: string) => void;
  mapsApiKey?: string;
}

export function BuildingGrid({
  buildings,
  units,
  selectedBuildingSlug,
  onSelectBuilding,
  onToggleFavorite,
  mapsApiKey,
}: BuildingGridProps) {
  if (buildings.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-10 text-center">
        <Building2 className="mx-auto h-8 w-8 text-slate-500" />
        <h3 className="mt-3 text-base font-semibold text-white">
          No buildings match your active filters
        </h3>
        <p className="mt-1 text-xs text-slate-400">
          Try widening the maximum station walk time or clearing city filters.
        </p>
      </div>
    );
  }

  return (
    <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
      {buildings.map((building) => {
        const unitCount = units.filter(
          (u) => u.is_active && u.building_slug === building.slug
        ).length;

        return (
          <BuildingCard
            key={building.slug}
            building={building}
            unitCount={unitCount}
            isSelected={selectedBuildingSlug === building.slug}
            onSelectBuilding={onSelectBuilding}
            onToggleFavorite={onToggleFavorite}
            mapsApiKey={mapsApiKey}
          />
        );
      })}
    </div>
  );
}

