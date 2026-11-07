import {
  Building2,
  Calendar,
  Cat,
  Clock,
  Cpu,
  ExternalLink,
  MapPin,
  TrainFront,
  Users,
} from "lucide-react";
import { SEED_BUILDINGS } from "@/data/seed-buildings";
import type { MetroNorthLine, ScraperEngine } from "@/types/database";

const LINE_BADGE_STYLES: Record<MetroNorthLine, string> = {
  "New Haven Line": "bg-red-500/15 text-red-300 border-red-500/30",
  "Harlem Line": "bg-blue-500/15 text-blue-300 border-blue-500/30",
  "Hudson Line": "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
};

const ENGINE_BADGE_STYLES: Record<ScraperEngine, string> = {
  rentcafe: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  realpage: "bg-purple-500/15 text-purple-300 border-purple-500/30",
  bozzuto: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
  avalon: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  custom: "bg-slate-500/20 text-slate-300 border-slate-500/30",
};

export default function HomePage() {
  return (
    <main className="mx-auto max-w-7xl px-6 py-10">
      {/* Header Banner */}
      <header className="mb-10 rounded-2xl border border-slate-800 bg-slate-900/70 p-8 shadow-xl backdrop-blur">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div>
            <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
              <Building2 className="h-3.5 w-3.5" />
              Phase 1 Registry Active
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              Westchester Luxury 2BR Tracker
            </h1>
            <p className="mt-2 max-w-2xl text-sm text-slate-400">
              Automated apartment discovery, pricing comparison, and dual-reviewer
              evaluation hub for Zachary &amp; Ima across Westchester County.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Calendar className="h-4 w-4 text-sky-400" />
                Move-In Window
              </div>
              <p className="mt-1 text-sm font-semibold text-white">
                Apr 15–30, 2027
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Building2 className="h-4 w-4 text-indigo-400" />
                Target Layout
              </div>
              <p className="mt-1 text-sm font-semibold text-white">
                2BR / 2BA &amp; 1BA
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Cat className="h-4 w-4 text-amber-400" />
                Pet Filter
              </div>
              <p className="mt-1 text-sm font-semibold text-white">
                2 Cats Allowed
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Users className="h-4 w-4 text-emerald-400" />
                Reviewers
              </div>
              <p className="mt-1 text-sm font-semibold text-white">
                Zach &amp; Ima
              </p>
            </div>
          </div>
        </div>
      </header>

      {/* Building Registry Grid */}
      <section>
        <div className="mb-5 flex items-center justify-between">
          <div>
            <h2 className="text-xl font-semibold text-white">
              Target Luxury Properties ({SEED_BUILDINGS.length})
            </h2>
            <p className="text-xs text-slate-400">
              Pre-populated in Supabase (`supabase/seed.sql`) and Python scraper
              registry (`scraper/config.py`).
            </p>
          </div>
        </div>

        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {SEED_BUILDINGS.map((building) => (
            <article
              key={building.slug}
              className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/60 p-5 transition hover:border-slate-700 hover:bg-slate-900"
            >
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h3 className="text-lg font-semibold text-white">
                      {building.name}
                    </h3>
                    <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-400">
                      <MapPin className="h-3.5 w-3.5 text-slate-500" />
                      {building.address}
                    </p>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium uppercase ${
                      ENGINE_BADGE_STYLES[building.scraper_engine]
                    }`}
                  >
                    <Cpu className="h-3 w-3" />
                    {building.scraper_engine}
                  </span>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium ${
                      LINE_BADGE_STYLES[building.metro_north_line]
                    }`}
                  >
                    <TrainFront className="h-3.5 w-3.5" />
                    {building.metro_north_station} ({building.metro_north_line})
                  </span>

                  <span className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800/80 px-2.5 py-1 text-xs text-slate-300">
                    <Clock className="h-3.5 w-3.5 text-sky-400" />
                    {building.walk_time_minutes} min walk
                  </span>
                </div>
              </div>

              <div className="mt-5 border-t border-slate-800/80 pt-3.5 flex items-center justify-between text-xs text-slate-400">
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

                <a
                  href={building.website_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-medium text-sky-400 hover:text-sky-300"
                >
                  Website
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}

