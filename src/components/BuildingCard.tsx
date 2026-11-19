"use client";

import { useEffect, useState } from "react";
import {
  Camera,
  Cat,
  Clock,
  Cpu,
  ExternalLink,
  Filter,
  MapPin,
  Star,
  Timer,
  TrainFront,
} from "lucide-react";
import { FavoriteStarButton } from "@/components/FavoriteStarButton";
import { getMunicipalityTheme } from "@/lib/colors";
import type { Building, ScraperEngine, TransitLine } from "@/types/database";

const LINE_BADGE_STYLES: Record<TransitLine, string> = {
  "New Haven Line": "bg-red-500/15 text-red-300 border-red-500/30",
  "Harlem Line": "bg-blue-500/15 text-blue-300 border-blue-500/30",
  "Hudson Line": "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  "NYC Subway": "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
};

const ENGINE_BADGE_STYLES: Record<ScraperEngine, string> = {
  rentcafe: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  realpage: "bg-purple-500/15 text-purple-300 border-purple-500/30",
  bozzuto: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
  avalon: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  custom: "bg-slate-500/20 text-slate-300 border-slate-500/30",
};

interface BuildingCardProps {
  building: Building;
  unitCount: number;
  isSelected: boolean;
  onSelectBuilding: (slug: string | null) => void;
  onToggleFavorite?: (slug: string) => void;
  mapsApiKey?: string;
}

export function BuildingCard({
  building,
  unitCount,
  isSelected,
  onSelectBuilding,
  onToggleFavorite,
  mapsApiKey,
}: BuildingCardProps) {
  const [hasImageError, setHasImageError] = useState(false);
  const theme = getMunicipalityTheme(building.city);

  const apiKey =
    mapsApiKey ??
    process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY ??
    process.env.GOOGLE_PLACES_API_KEY;

  useEffect(() => {
    setHasImageError(false);
  }, [building.slug, building.latitude, building.longitude]);

  const canShowStreetView = Boolean(
    apiKey &&
      typeof building.latitude === "number" &&
      typeof building.longitude === "number" &&
      !isNaN(building.latitude) &&
      !isNaN(building.longitude) &&
      building.has_street_view !== false &&
      !hasImageError
  );

  const streetViewUrl = canShowStreetView
    ? `https://maps.googleapis.com/maps/api/streetview?size=640x320&location=${building.latitude},${building.longitude}&fov=80&pitch=5&return_error_code=true&key=${apiKey}`
    : null;

  return (
    <article
      className={`flex flex-col justify-between rounded-xl border p-5 transition ${
        isSelected
          ? "border-sky-500/70 bg-slate-900 shadow-lg shadow-sky-950/40"
          : `${theme.borderSubtle} bg-slate-900/60 hover:${theme.border} hover:bg-slate-900`
      }`}
    >
      <div>
        {streetViewUrl && (
          <div className="relative -mx-5 -mt-5 mb-4 h-36 w-[calc(100%+2.5rem)] overflow-hidden rounded-t-xl bg-slate-950">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={streetViewUrl}
              alt={`Street View exterior of ${building.name}`}
              className="h-full w-full object-cover transition-transform duration-300 hover:scale-105"
              loading="lazy"
              onError={() => setHasImageError(true)}
            />
            <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-slate-900 via-transparent to-black/30" />
            <div className="absolute bottom-2 left-3 flex items-center gap-1 rounded bg-slate-900/80 px-2 py-0.5 text-[10px] font-medium text-slate-300 backdrop-blur-xs">
              <Camera className="h-3 w-3 text-sky-400" />
              <span>Exterior</span>
            </div>
          </div>
        )}

        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-semibold ${theme.badge}`}
              >
                <MapPin className="h-3 w-3" />
                {building.city}
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium uppercase ${
                  ENGINE_BADGE_STYLES[building.scraper_engine]
                }`}
              >
                <Cpu className="h-3 w-3" />
                {building.scraper_engine}
              </span>

              {typeof building.google_rating === "number" &&
                !isNaN(building.google_rating) &&
                building.google_rating > 0 && (
                  building.google_maps_url ? (
                    <a
                      href={building.google_maps_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      title={`Open Google Maps reviews for ${building.name} (${building.google_rating.toFixed(1)} stars, ${building.google_review_count ?? 0} reviews)`}
                      className="inline-flex items-center gap-1 rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-300 transition hover:border-amber-400/60 hover:bg-amber-500/20 hover:text-amber-200"
                    >
                      <Star className="h-3 w-3 fill-amber-400 text-amber-400 shrink-0" />
                      <span>{building.google_rating.toFixed(1)}</span>
                      {building.google_review_count != null && building.google_review_count > 0 && (
                        <span className="text-amber-400/70">
                          ({building.google_review_count.toLocaleString()})
                        </span>
                      )}
                    </a>
                  ) : (
                    <span
                      title={`Google Maps reviews: ${building.google_rating.toFixed(1)} stars`}
                      className="inline-flex items-center gap-1 rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-300"
                    >
                      <Star className="h-3 w-3 fill-amber-400 text-amber-400 shrink-0" />
                      <span>{building.google_rating.toFixed(1)}</span>
                      {building.google_review_count != null && building.google_review_count > 0 && (
                        <span className="text-amber-400/70">
                          ({building.google_review_count.toLocaleString()})
                        </span>
                      )}
                    </span>
                  )
                )}
            </div>
            <h3 className="mt-2 text-lg font-semibold text-white">
              {building.name}
            </h3>
            <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-400">
              <MapPin className="h-3.5 w-3.5 shrink-0 text-slate-500" />
              {building.address}
            </p>
          </div>

          {onToggleFavorite && (
            <FavoriteStarButton
              isFavorite={Boolean(building.is_favorite)}
              buildingName={building.name}
              onToggle={() => onToggleFavorite(building.slug)}
            />
          )}
        </div>

        {/* Transit, Walk Time, Peak GCT Commute & 2-Cat Badges */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium ${
              LINE_BADGE_STYLES[building.line]
            }`}
          >
            <TrainFront className="h-3.5 w-3.5" />
            {building.station} &bull; {building.line}
          </span>

          <span
            title={
              typeof building.station_walk_meters === "number"
                ? `Google Routes verified walking distance: ${building.station_walk_meters} meters to ${building.station} station`
                : undefined
            }
            className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800/80 px-2.5 py-1 text-xs text-slate-200"
          >
            <Clock className="h-3.5 w-3.5 text-sky-400" />
            {building.station_walk_minutes ?? building.walk_time_minutes} min walk
          </span>

          <span className="inline-flex items-center gap-1 rounded-md border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-1 text-xs font-medium text-indigo-300">
            <Timer className="h-3.5 w-3.5 text-indigo-400" />
            ~{building.peak_commute_minutes}m to GCT
          </span>

          {typeof building.commute_230_park_minutes === "number" && (
            <span
              title={`Google Routes door-to-door morning commute to 230 Park Ave S (departs 8:00 AM weekday): ${building.commute_230_park_minutes} min`}
              className="inline-flex items-center gap-1.5 rounded-md border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 text-xs font-medium text-blue-300"
            >
              <TrainFront className="h-3.5 w-3.5 text-blue-400" />
              230 Park: {building.commute_230_park_minutes}m
            </span>
          )}

          {typeof building.commute_saks_minutes === "number" && (
            <span
              title={`Google Routes door-to-door morning commute to Saks Fifth Avenue (611 5th Ave, departs 8:00 AM weekday): ${building.commute_saks_minutes} min`}
              className="inline-flex items-center gap-1.5 rounded-md border border-purple-500/30 bg-purple-500/10 px-2.5 py-1 text-xs font-medium text-purple-300"
            >
              <TrainFront className="h-3.5 w-3.5 text-purple-400" />
              Saks 5th Ave: {building.commute_saks_minutes}m
            </span>
          )}

          <span className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-300">
            <Cat className="h-3.5 w-3.5" />
            2-Cat Friendly
          </span>
        </div>
      </div>

      <div className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-3.5 text-xs text-slate-400">
        <div className="flex items-center gap-3">
          <span>
            Parking:{" "}
            <strong className="text-slate-200">
              {building.parking_monthly_fee
                ? `$${building.parking_monthly_fee}/mo`
                : "TBD"}
            </strong>
          </span>
          <span>
            Amenity:{" "}
            <strong className="text-slate-200">
              {building.amenity_fee_annual
                ? `$${building.amenity_fee_annual}/yr`
                : "TBD"}
            </strong>
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() =>
              onSelectBuilding(isSelected ? null : building.slug)
            }
            className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-medium transition ${
              isSelected
                ? "border-sky-500/60 bg-sky-500/20 text-sky-200"
                : "border-slate-700 bg-slate-800 text-slate-300 hover:border-slate-600 hover:text-white"
            }`}
          >
            <Filter className="h-3 w-3" />
            {unitCount} {unitCount === 1 ? "Unit" : "Units"}
          </button>

          <a
            href={building.website_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 rounded-md border border-slate-700/80 bg-slate-800/50 px-2.5 py-1 font-medium text-sky-400 transition hover:border-sky-500/40 hover:text-sky-300"
          >
            Website
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      </div>
    </article>
  );
}

