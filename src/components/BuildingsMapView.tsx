"use client";

import { useEffect, useMemo, useState } from "react";
import {
  APIProvider,
  InfoWindow,
  Map,
  Marker,
  useMap,
} from "@vis.gl/react-google-maps";
import {
  Building2,
  Camera,
  Clock,
  Filter,
  Home,
  MapPin,
  Pin,
  Star,
  Timer,
  TrainFront,
} from "lucide-react";
import { FavoriteStarButton } from "@/components/FavoriteStarButton";
import { getMunicipalityTheme } from "@/lib/colors";
import { getUnitPricePerSqFt } from "@/lib/pricing";
import type { Building, Unit } from "@/types/database";

export interface BuildingsMapViewProps {
  buildings: Building[];
  units: Unit[];
  baselineBuilding?: Building | null;
  baselineUnit?: Unit | null;
  selectedBuildingSlug?: string | null;
  onSelectBuilding: (slug: string | null) => void;
  onToggleFavorite?: (slug: string) => void;
  mapsApiKey?: string;
  className?: string;
}

// ---------------------------------------------------------------------------
// SVG Pin Definitions (High-DPI Data URIs)
// ---------------------------------------------------------------------------

const BASELINE_PIN_SVG = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 46" width="36" height="46">
  <path d="M18 1C8.61 1 1 8.61 1 18c0 13 15.6 26.2 16.3 26.8.3.3.5.5.7.5s.4-.2.7-.5C19.4 44.2 35 31 35 18 35 8.61 27.39 1 18 1z" fill="#0891b2" stroke="#ffffff" stroke-width="2.5"/>
  <path d="M18 9.5L10.5 16h2.2v7h4v-4.5h2.6V23h4v-7h2.2L18 9.5z" fill="#ffffff"/>
</svg>`;
const BASELINE_PIN_URI = `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(BASELINE_PIN_SVG)}`;

const FAVORITE_PIN_SVG = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 42" width="32" height="42">
  <path d="M16 1C7.72 1 1 7.72 1 16c0 11.5 13.8 23.8 14.5 24.4.3.3.7.4.5.4s.8-.1 1-.4C17.2 39.8 31 27.5 31 16 31 7.72 24.28 1 16 1z" fill="#f59e0b" stroke="#ffffff" stroke-width="2"/>
  <polygon points="16,7 18.3,12.2 23.8,12.7 19.7,16.4 20.9,21.8 16,19 11.1,21.8 12.3,16.4 8.2,12.7 13.7,12.2" fill="#ffffff"/>
</svg>`;
const FAVORITE_PIN_URI = `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(FAVORITE_PIN_SVG)}`;

const SELECTED_PIN_SVG = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 34 44" width="34" height="44">
  <path d="M17 1C8.16 1 1 8.16 1 17c0 12.5 14.8 25 15.4 25.5.3.3.4.5.6.5s.4-.2.6-.5C18.2 42 33 29.5 33 17 33 8.16 25.84 1 17 1z" fill="#06b6d4" stroke="#ffffff" stroke-width="2.5"/>
  <circle cx="17" cy="16" r="7" fill="none" stroke="#ffffff" stroke-width="2"/>
  <circle cx="17" cy="16" r="3" fill="#ffffff"/>
</svg>`;
const SELECTED_PIN_URI = `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(SELECTED_PIN_SVG)}`;

const STANDARD_PIN_SVG = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 28 38" width="28" height="38">
  <path d="M14 1C6.82 1 1 6.82 1 14c0 10 11.8 21.6 12.4 22.2.3.3.4.4.6.4s.4-.1.6-.4C15.2 35.6 27 24 27 14 27 6.82 21.18 1 14 1z" fill="#0284c7" stroke="#ffffff" stroke-width="1.5"/>
  <circle cx="14" cy="14" r="4.5" fill="#ffffff"/>
</svg>`;
const STANDARD_PIN_URI = `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(STANDARD_PIN_SVG)}`;

function getPinIcon(
  type: "baseline" | "favorite" | "selected" | "standard"
): google.maps.Icon | string {
  let url: string;
  let width: number;
  let height: number;

  switch (type) {
    case "baseline":
      url = BASELINE_PIN_URI;
      width = 36;
      height = 46;
      break;
    case "selected":
      url = SELECTED_PIN_URI;
      width = 34;
      height = 44;
      break;
    case "favorite":
      url = FAVORITE_PIN_URI;
      width = 32;
      height = 42;
      break;
    case "standard":
    default:
      url = STANDARD_PIN_URI;
      width = 28;
      height = 38;
      break;
  }

  if (
    typeof window !== "undefined" &&
    typeof google !== "undefined" &&
    google.maps?.Point &&
    google.maps?.Size
  ) {
    return {
      url,
      scaledSize: new google.maps.Size(width, height),
      anchor: new google.maps.Point(width / 2, height),
    };
  }
  return url;
}

// ---------------------------------------------------------------------------
// Dark Mode Map Styles (Slate 900 Palette)
// ---------------------------------------------------------------------------

const DARK_MAP_STYLES: google.maps.MapTypeStyle[] = [
  { elementType: "geometry", stylers: [{ color: "#1e293b" }] },
  { elementType: "labels.text.stroke", stylers: [{ color: "#0f172a" }] },
  { elementType: "labels.text.fill", stylers: [{ color: "#94a3b8" }] },
  {
    featureType: "administrative.locality",
    elementType: "labels.text.fill",
    stylers: [{ color: "#cbd5e1" }],
  },
  {
    featureType: "poi",
    elementType: "labels.text.fill",
    stylers: [{ color: "#64748b" }],
  },
  {
    featureType: "poi.park",
    elementType: "geometry",
    stylers: [{ color: "#13232c" }],
  },
  {
    featureType: "poi.park",
    elementType: "labels.text.fill",
    stylers: [{ color: "#475569" }],
  },
  {
    featureType: "road",
    elementType: "geometry",
    stylers: [{ color: "#334155" }],
  },
  {
    featureType: "road",
    elementType: "geometry.stroke",
    stylers: [{ color: "#1e293b" }],
  },
  {
    featureType: "road",
    elementType: "labels.text.fill",
    stylers: [{ color: "#94a3b8" }],
  },
  {
    featureType: "road.highway",
    elementType: "geometry",
    stylers: [{ color: "#3b4f69" }],
  },
  {
    featureType: "road.highway",
    elementType: "geometry.stroke",
    stylers: [{ color: "#1e293b" }],
  },
  {
    featureType: "road.highway",
    elementType: "labels.text.fill",
    stylers: [{ color: "#cbd5e1" }],
  },
  {
    featureType: "transit",
    elementType: "geometry",
    stylers: [{ color: "#253346" }],
  },
  {
    featureType: "transit.station",
    elementType: "labels.text.fill",
    stylers: [{ color: "#38bdf8" }],
  },
  {
    featureType: "water",
    elementType: "geometry",
    stylers: [{ color: "#090d16" }],
  },
  {
    featureType: "water",
    elementType: "labels.text.fill",
    stylers: [{ color: "#475569" }],
  },
  {
    featureType: "water",
    elementType: "labels.text.stroke",
    stylers: [{ color: "#090d16" }],
  },
];

// ---------------------------------------------------------------------------
// Dynamic Bounds Auto-Fitter
// ---------------------------------------------------------------------------

function MapBoundsController({
  buildings,
  selectedBuildingSlug,
}: {
  buildings: Building[];
  selectedBuildingSlug?: string | null;
}) {
  const map = useMap();

  useEffect(() => {
    if (!map || typeof google === "undefined" || !google.maps?.LatLngBounds) {
      return;
    }

    const plottable = buildings.filter(
      (b) =>
        typeof b.latitude === "number" &&
        typeof b.longitude === "number" &&
        !isNaN(b.latitude) &&
        !isNaN(b.longitude)
    );

    if (plottable.length === 0) return;

    if (selectedBuildingSlug) {
      const selected = plottable.find((b) => b.slug === selectedBuildingSlug);
      if (selected && selected.latitude != null && selected.longitude != null) {
        map.panTo({ lat: selected.latitude, lng: selected.longitude });
        const currentZoom = map.getZoom() ?? 0;
        if (currentZoom < 14) {
          map.setZoom(14);
        }
        return;
      }
    }

    if (plottable.length === 1) {
      map.setCenter({
        lat: plottable[0].latitude!,
        lng: plottable[0].longitude!,
      });
      map.setZoom(14);
      return;
    }

    const bounds = new google.maps.LatLngBounds();
    plottable.forEach((b) => {
      bounds.extend({ lat: b.latitude!, lng: b.longitude! });
    });
    map.fitBounds(bounds, { top: 60, right: 60, bottom: 60, left: 60 });
  }, [map, buildings, selectedBuildingSlug]);

  return null;
}

// ---------------------------------------------------------------------------
// Main Component: BuildingsMapView
// ---------------------------------------------------------------------------

export function BuildingsMapView({
  buildings,
  units,
  baselineBuilding,
  baselineUnit,
  selectedBuildingSlug,
  onSelectBuilding,
  onToggleFavorite,
  mapsApiKey,
  className,
}: BuildingsMapViewProps) {
  const [activeBuildingSlug, setActiveBuildingSlug] = useState<string | null>(
    selectedBuildingSlug ?? null
  );
  const [failedStreetViews, setFailedStreetViews] = useState<Set<string>>(
    new Set()
  );

  const apiKey =
    mapsApiKey ??
    process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY ??
    process.env.GOOGLE_PLACES_API_KEY;

  // Sync active building with parent selectedBuildingSlug when it changes externally
  useEffect(() => {
    if (selectedBuildingSlug) {
      setActiveBuildingSlug(selectedBuildingSlug);
    }
  }, [selectedBuildingSlug]);

  // Combine Westchester buildings with the pinned baseline home (if enabled)
  const allMapBuildings = useMemo(() => {
    if (!baselineBuilding) return buildings;
    const alreadyPresent = buildings.some(
      (b) => b.slug === baselineBuilding.slug
    );
    return alreadyPresent ? buildings : [...buildings, baselineBuilding];
  }, [buildings, baselineBuilding]);

  // Plottable buildings with valid coordinates
  const plottableBuildings = useMemo(() => {
    return allMapBuildings.filter(
      (b) =>
        typeof b.latitude === "number" &&
        typeof b.longitude === "number" &&
        !isNaN(b.latitude) &&
        !isNaN(b.longitude)
    );
  }, [allMapBuildings]);

  // Active building currently selected for InfoWindow
  const activeBuilding = useMemo(() => {
    if (!activeBuildingSlug) return null;
    return allMapBuildings.find((b) => b.slug === activeBuildingSlug) ?? null;
  }, [allMapBuildings, activeBuildingSlug]);

  // Units for active building
  const activeBuildingUnits = useMemo(() => {
    if (!activeBuilding) return [];
    return units.filter(
      (u) => u.is_active && u.building_slug === activeBuilding.slug
    );
  }, [units, activeBuilding]);

  // Pricing display for active building
  const activePriceDisplay = useMemo(() => {
    if (activeBuildingUnits.length === 0) return "No active 2BR units";
    const rents = activeBuildingUnits
      .map((u) => u.net_effective_rent ?? u.rent_monthly)
      .filter((r): r is number => typeof r === "number" && !isNaN(r) && r > 0);

    if (rents.length === 0) return "Pricing TBD";
    const minRent = Math.min(...rents);
    const maxRent = Math.max(...rents);
    return minRent === maxRent
      ? `$${minRent.toLocaleString()}/mo`
      : `$${minRent.toLocaleString()} - $${maxRent.toLocaleString()}/mo`;
  }, [activeBuildingUnits]);

  // Defensive: Missing Google Maps API Key
  if (!apiKey) {
    return (
      <div
        className={`flex flex-col items-center justify-center rounded-2xl border border-slate-800 bg-slate-900/60 p-8 text-center ${
          className ?? "h-[500px] lg:h-[650px] w-full"
        }`}
      >
        <MapPin className="mb-3 h-10 w-10 text-slate-500" />
        <h3 className="text-base font-semibold text-white">
          Google Maps API Key Required
        </h3>
        <p className="mt-1 max-w-md text-xs text-slate-400">
          Please provide a Google Maps API key via the <code>mapsApiKey</code>{" "}
          prop, <code>NEXT_PUBLIC_GOOGLE_MAPS_API_KEY</code>, or{" "}
          <code>GOOGLE_PLACES_API_KEY</code> to enable the interactive map view.
        </p>
      </div>
    );
  }

  // Defensive: No plottable buildings
  if (plottableBuildings.length === 0) {
    return (
      <div
        className={`flex flex-col items-center justify-center rounded-2xl border border-slate-800 bg-slate-900/60 p-8 text-center ${
          className ?? "h-[500px] lg:h-[650px] w-full"
        }`}
      >
        <Building2 className="mb-3 h-10 w-10 text-slate-500" />
        <h3 className="text-base font-semibold text-white">
          No Geocoded Buildings Available
        </h3>
        <p className="mt-1 max-w-md text-xs text-slate-400">
          {buildings.length === 0
            ? "No buildings match your active filters."
            : "Active buildings currently do not have geographic coordinates cached. Run the scraper with geocoding enabled to populate them."}
        </p>
      </div>
    );
  }

  const activeTheme = activeBuilding
    ? getMunicipalityTheme(activeBuilding.city)
    : null;

  const canShowStreetView = Boolean(
    activeBuilding &&
      apiKey &&
      activeBuilding.latitude != null &&
      activeBuilding.longitude != null &&
      activeBuilding.has_street_view !== false &&
      !failedStreetViews.has(activeBuilding.slug)
  );

  return (
    <div
      className={`relative overflow-hidden rounded-2xl border border-slate-800 bg-slate-950 ${
        className ?? "h-[500px] lg:h-[650px] w-full"
      }`}
    >
      <APIProvider apiKey={apiKey}>
        <Map
          style={{ width: "100%", height: "100%" }}
          defaultCenter={{ lat: 40.97, lng: -73.8 }}
          defaultZoom={11}
          gestureHandling="greedy"
          disableDefaultUI={false}
          styles={DARK_MAP_STYLES}
        >
          <MapBoundsController
            buildings={plottableBuildings}
            selectedBuildingSlug={selectedBuildingSlug}
          />

          {plottableBuildings.map((building) => {
            const isBaseline = Boolean(building.is_baseline);
            const isSelected = !isBaseline && building.slug === selectedBuildingSlug;
            const isFav = !isBaseline && Boolean(building.is_favorite);
            const pinType = isBaseline
              ? "baseline"
              : isSelected
              ? "selected"
              : isFav
              ? "favorite"
              : "standard";
            const zIndex = isBaseline
              ? 250
              : isSelected
              ? 200
              : isFav
              ? 150
              : 50;

            return (
              <Marker
                key={building.slug}
                position={{ lat: building.latitude!, lng: building.longitude! }}
                title={
                  isBaseline
                    ? `${building.name} — Current Apt (LIC Baseline)`
                    : building.name
                }
                icon={getPinIcon(pinType)}
                zIndex={zIndex}
                onClick={() => setActiveBuildingSlug(building.slug)}
              />
            );
          })}

          {activeBuilding &&
            typeof activeBuilding.latitude === "number" &&
            typeof activeBuilding.longitude === "number" && (
              <InfoWindow
                position={{
                  lat: activeBuilding.latitude,
                  lng: activeBuilding.longitude,
                }}
                pixelOffset={[0, -38]}
                maxWidth={320}
                onCloseClick={() => setActiveBuildingSlug(null)}
              >
                <div className="w-72 max-w-[calc(100vw-3rem)] p-1 text-slate-100">
                  {/* Street View Thumbnail */}
                  {canShowStreetView && (
                    <div className="relative mb-2.5 h-28 w-full overflow-hidden rounded-lg bg-slate-950">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={`https://maps.googleapis.com/maps/api/streetview?size=400x200&location=${activeBuilding.latitude},${activeBuilding.longitude}&fov=80&pitch=5&return_error_code=true&key=${apiKey}`}
                        alt={`Street View of ${activeBuilding.name}`}
                        className="h-full w-full object-cover"
                        loading="lazy"
                        onError={() =>
                          setFailedStreetViews((prev) =>
                            new Set(prev).add(activeBuilding.slug)
                          )
                        }
                      />
                      <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-slate-950/70 via-transparent to-transparent" />
                      <div className="absolute bottom-1.5 left-2 flex items-center gap-1 rounded bg-slate-900/80 px-1.5 py-0.5 text-[9px] font-medium text-slate-300 backdrop-blur-xs">
                        <Camera className="h-2.5 w-2.5 text-sky-400" />
                        <span>Exterior</span>
                      </div>
                    </div>
                  )}

                  {/* Header: Municipality Badge, Google Rating, Name & Favorite Star */}
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="mb-1 flex flex-wrap items-center gap-1.5">
                        {activeBuilding.is_baseline && (
                          <span className="inline-flex items-center gap-1 rounded border border-cyan-400/50 bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-cyan-200">
                            <Home className="h-2.5 w-2.5" />
                            Current Apt (LIC Baseline)
                          </span>
                        )}

                        {activeTheme && (
                          <span
                            className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-semibold ${activeTheme.badge}`}
                          >
                            <MapPin className="h-2.5 w-2.5" />
                            {activeBuilding.city}
                          </span>
                        )}

                        {!activeBuilding.is_baseline &&
                          typeof activeBuilding.google_rating === "number" &&
                          !isNaN(activeBuilding.google_rating) &&
                          activeBuilding.google_rating > 0 && (
                            <span className="inline-flex items-center gap-0.5 rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
                              <Star className="h-2.5 w-2.5 fill-amber-400 text-amber-400 shrink-0" />
                              <span>
                                {activeBuilding.google_rating.toFixed(1)}
                              </span>
                              {activeBuilding.google_review_count != null &&
                                activeBuilding.google_review_count > 0 && (
                                  <span className="text-[9px] text-amber-400/70">
                                    ({activeBuilding.google_review_count})
                                  </span>
                                )}
                            </span>
                          )}
                      </div>

                      <h4 className="truncate text-sm font-bold text-white">
                        {activeBuilding.name}
                        {activeBuilding.is_baseline && baselineUnit
                          ? ` — Unit ${baselineUnit.unit_number}`
                          : ""}
                      </h4>
                      <p className="truncate text-[11px] text-slate-400">
                        {activeBuilding.address}
                      </p>
                    </div>

                    {!activeBuilding.is_baseline && onToggleFavorite && (
                      <FavoriteStarButton
                        isFavorite={Boolean(activeBuilding.is_favorite)}
                        buildingName={activeBuilding.name}
                        onToggle={() => onToggleFavorite(activeBuilding.slug)}
                        size="sm"
                      />
                    )}
                  </div>

                  {/* Commute Badges Grid */}
                  <div className="mt-2.5 grid grid-cols-2 gap-1.5 text-[10px]">
                    <div className="flex items-center gap-1 rounded bg-slate-800/80 px-2 py-1 text-slate-300">
                      <Clock className="h-3 w-3 shrink-0 text-sky-400" />
                      <span>
                        {activeBuilding.station_walk_minutes ??
                          activeBuilding.walk_time_minutes}
                        m walk
                      </span>
                    </div>

                    <div className="flex items-center gap-1 rounded bg-indigo-500/10 px-2 py-1 text-indigo-300">
                      <Timer className="h-3 w-3 shrink-0 text-indigo-400" />
                      <span>
                        ~{activeBuilding.peak_commute_minutes}m{" "}
                        {activeBuilding.is_baseline ? "Midtown" : "GCT"}
                      </span>
                    </div>

                    {typeof activeBuilding.commute_230_park_minutes ===
                      "number" && (
                      <div className="flex items-center gap-1 rounded bg-blue-500/10 px-2 py-1 text-blue-300">
                        <TrainFront className="h-3 w-3 shrink-0 text-blue-400" />
                        <span>
                          230 Park: {activeBuilding.commute_230_park_minutes}m
                        </span>
                      </div>
                    )}

                    {typeof activeBuilding.commute_saks_minutes ===
                      "number" && (
                      <div className="flex items-center gap-1 rounded bg-purple-500/10 px-2 py-1 text-purple-300">
                        <TrainFront className="h-3 w-3 shrink-0 text-purple-400" />
                        <span>
                          Saks: {activeBuilding.commute_saks_minutes}m
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Available Units & Pricing Range (or Baseline Summary) */}
                  {activeBuilding.is_baseline && baselineUnit ? (
                    <div className="mt-2.5 space-y-1.5 border-t border-slate-800 pt-2 text-[11px]">
                      <div className="flex items-center justify-between">
                        <span className="text-slate-300">
                          {baselineUnit.layout} &bull;{" "}
                          {baselineUnit.sqft?.toLocaleString()} sq ft
                        </span>
                        <span className="font-semibold text-cyan-300">
                          $
                          {baselineUnit.rent_monthly?.toLocaleString("en-US", {
                            minimumFractionDigits: 2,
                            maximumFractionDigits: 2,
                          })}
                          /mo
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-[10px] text-slate-400">
                        <span className="inline-flex items-center gap-1 text-cyan-300/90">
                          <Pin className="h-2.5 w-2.5" />
                          Pinned Read-Only Reference
                        </span>
                        <span className="font-semibold text-amber-300">
                          {getUnitPricePerSqFt(baselineUnit) != null
                            ? `$${getUnitPricePerSqFt(baselineUnit)!.toFixed(2)}/sf`
                            : ""}
                        </span>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="mt-2.5 flex items-center justify-between border-t border-slate-800 pt-2 text-[11px]">
                        <span className="text-slate-400">
                          {activeBuildingUnits.length}{" "}
                          {activeBuildingUnits.length === 1
                            ? "2BR Unit"
                            : "2BR Units"}
                        </span>
                        <span className="font-semibold text-emerald-400">
                          {activePriceDisplay}
                        </span>
                      </div>

                      {/* Action Button: Filter Units */}
                      <button
                        type="button"
                        onClick={() => {
                          onSelectBuilding(
                            selectedBuildingSlug === activeBuilding.slug
                              ? null
                              : activeBuilding.slug
                          );
                        }}
                        className={`mt-2.5 flex w-full items-center justify-center gap-1.5 rounded-lg border py-1.5 text-xs font-semibold transition ${
                          selectedBuildingSlug === activeBuilding.slug
                            ? "border-sky-500/60 bg-sky-500/20 text-sky-200 hover:bg-sky-500/30"
                            : "border-slate-700 bg-slate-800 text-slate-200 hover:border-slate-600 hover:bg-slate-700 hover:text-white"
                        }`}
                      >
                        <Filter className="h-3 w-3" />
                        {selectedBuildingSlug === activeBuilding.slug
                          ? "Clear Building Filter"
                          : "Filter Units to this Building"}
                      </button>
                    </>
                  )}
                </div>
              </InfoWindow>
            )}
        </Map>
      </APIProvider>

      {baselineBuilding && (
        <button
          type="button"
          onClick={() => setActiveBuildingSlug(baselineBuilding.slug)}
          className="absolute bottom-3 left-3 z-10 inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/50 bg-slate-950/90 px-2.5 py-1.5 text-[11px] font-semibold text-cyan-200 shadow-lg backdrop-blur transition hover:border-cyan-300 hover:bg-cyan-950/90"
          title={`Focus ${baselineBuilding.name} (${baselineBuilding.address})`}
        >
          <Home className="h-3.5 w-3.5 text-cyan-400" />
          <span>
            Current Apt: {baselineBuilding.name}
            {baselineUnit ? ` ${baselineUnit.unit_number}` : ""}
          </span>
        </button>
      )}
    </div>
  );
}
