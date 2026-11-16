"use client";

import { Star } from "lucide-react";

interface FavoriteStarButtonProps {
  isFavorite: boolean;
  buildingName?: string;
  onToggle: () => void;
  size?: "sm" | "md";
}

/**
 * Toggle button for marking a building as a favorite (persisted in Firestore).
 */
export function FavoriteStarButton({
  isFavorite,
  buildingName,
  onToggle,
  size = "md",
}: FavoriteStarButtonProps) {
  const iconSize = size === "sm" ? "h-3.5 w-3.5" : "h-4 w-4";
  const buttonPadding = size === "sm" ? "p-1" : "p-1.5";
  const titleText = isFavorite
    ? `Remove ${buildingName ?? "building"} from favorites`
    : `Favorite ${buildingName ?? "building"}`;

  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        onToggle();
      }}
      aria-label="Favorite building"
      aria-pressed={isFavorite}
      title={titleText}
      className={`inline-flex items-center justify-center rounded-lg border transition shrink-0 ${buttonPadding} ${
        isFavorite
          ? "border-amber-500/50 bg-amber-500/15 text-amber-300 hover:bg-amber-500/25"
          : "border-slate-700/80 bg-slate-800/70 text-slate-400 hover:border-slate-600 hover:bg-slate-800 hover:text-amber-300"
      }`}
    >
      <Star
        className={`${iconSize} ${
          isFavorite ? "fill-amber-400 text-amber-400" : ""
        }`}
      />
    </button>
  );
}
