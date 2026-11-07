# AGENTS.md — Westchester Rentals (`westchester-rentals`)

## 1. Project Overview & Domain Context
`westchester-rentals` is a luxury apartment tracking, evaluation, and automated web-scraping application built for **Zachary** (`Zach`) and **Ima** (`Ima`).

### Core Search Criteria
- **Target Geography**: Westchester County, NY (`New Rochelle`, `White Plains`, `Yonkers`, `Mount Vernon`, `Mamaroneck`, `Harrison`)
- **Target Layouts**: 2-Bedroom apartments (`2BR / 2BA`, `2BR / 1BA`, `2 Bedroom`)
- **Move-In Window**: **April 15 – April 30, 2027** (tracking broader April 2027 availability)
- **Pet Requirement**: Cat-friendly (`Cats allowed` — accommodating **2 cats**)
- **Commute Priority**: Walking proximity (`walk_time_minutes`) to Metro-North stations across the `New Haven Line`, `Harlem Line`, and `Hudson Line`

---

## 2. Directory Structure

```text
westchester-rentals/
├── AGENTS.md                        # Architecture & engineering guidelines for AI agents
├── .env.example                     # Template for required environment variables
├── package.json                     # Next.js 15 + React 19 + Tailwind v4 + Lucide dependencies
├── tsconfig.json                    # TypeScript configuration (@/* -> ./src/*)
├── src/
│   ├── app/                         # Next.js App Router pages, layouts, and API routes
│   │   ├── globals.css              # Tailwind CSS v4 styles and theme variables
│   │   ├── layout.tsx               # Root application layout
│   │   └── page.tsx                 # Dashboard & building/unit tracker interface
│   ├── components/                  # Reusable UI components (Server & Client)
│   ├── data/                        # Static seed fallback / target registry metadata
│   ├── lib/                         # Shared utilities and Supabase client helpers
│   │   └── supabase.ts              # Typed Supabase client initialization
│   └── types/                       # Shared TypeScript interfaces
│       └── database.ts              # Relational types mirroring Supabase schema
├── supabase/
│   ├── migrations/
│   │   └── 001_initial_schema.sql   # Relational DDL: buildings, units, evaluations
│   └── seed.sql                     # Initial 10 Westchester luxury apartment properties
└── scraper/
    ├── requirements.txt             # Python dependencies (httpx, playwright, bs4, pydantic, supabase)
    ├── config.py                    # Structured registry of buildings, engines, and search filters
    └── engines/
        └── __init__.py              # BaseScraperEngine ABC & ScrapedUnitPayload Pydantic schema
```

---

## 3. Environment Variable Requirements

Create a `.env.local` (for Next.js) and/or `.env` (for the Python scraper) in the project root with:

| Variable | Scope | Description |
| :--- | :--- | :--- |
| `NEXT_PUBLIC_SUPABASE_URL` | Frontend & Scraper | Supabase project URL (`https://<project>.supabase.co`) |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Frontend | Supabase anonymous public key for browser/SSR reads & RLS writes |
| `SUPABASE_SERVICE_ROLE_KEY` | Scraper / Backend Only | Privileged service role key used by Python ingestion scrapers to upsert units. **Never expose to client components.** |

---

## 4. UI Component & Frontend Standards

1. **Path Aliases**: Always import project modules using `@/*` (mapped to `./src/*`), e.g. `import { supabase } from "@/lib/supabase"`.
2. **Next.js App Router Conventions**:
   - Default to **React Server Components (RSC)** for data fetching and initial rendering.
   - Add `"use client"` strictly at the leaf component level when interactive state (filters, ratings, status toggles, notes modals) is required.
3. **Styling & Icons**:
   - Use **Tailwind CSS** utility classes with clean, high-contrast typography and responsive grid layouts.
   - Use **`lucide-react`** for all iconography (train lines, walk times, pet badges, star ratings, external links).
4. **Total Cost Transparency**:
   - Whenever displaying unit pricing, surface `rent_monthly`, `gross_rent`, `net_effective_rent`, `concession_notes`, and building-level fees (`parking_monthly_fee`, `amenity_fee_annual`) so Zach and Ima can evaluate true monthly cost.
5. **Dual-Reviewer Workflow**:
   - Every unit supports independent evaluations from `'Zach'` and `'Ima'` (`rating` 1–5, `status` in `'Shortlist' | 'Tour Requested' | 'Toured' | 'Applied' | 'Rejected'`, and `notes`).

---

## 5. Background Scraper Standards

1. **Engine Abstraction**:
   - All property scrapers in `scraper/engines/` must inherit from `BaseScraperEngine` (`scraper/engines/__init__.py`) and normalize output into `ScrapedUnitPayload` Pydantic models before database persistence.
   - Supported engine types (`scraper_engine`): `'rentcafe'`, `'realpage'`, `'bozzuto'`, `'avalon'`, `'custom'`.
2. **Idempotent Upserts & Lifecycle Tracking**:
   - Upsert units using the composite unique constraint `(building_id, unit_number, floorplan_name)` (`UNIQUE NULLS NOT DISTINCT`).
   - On every scrape run:
     - Newly discovered units set `first_seen_at = now()`, `last_seen_at = now()`, `is_active = true`.
     - Existing units still listed update `last_seen_at = now()`, `rent_monthly`, `gross_rent`, `net_effective_rent`, `available_date`, and `is_active = true`.
     - Previously active units for that `building_id` missing from a successful full scrape should be marked `is_active = false` (never hard-deleted, preserving historical `evaluations`).
3. **Filtering Rules**:
   - Filter to **2-bedroom layouts** (`bedrooms == 2` or layout matching `['2 Bedroom', '2BR']`).
   - Prioritize availability matching the **April 2027** move-in window (specifically targeting **April 15–30, 2027**).
   - Verify building pet policy supports **2 cats**.
4. **Polite Scraping & Resilience**:
   - Use realistic headers, bounded concurrency, exponential backoff in `httpx` / `playwright`, and structured logging per building slug so a single site failure never aborts the entire batch run.

