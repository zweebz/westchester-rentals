# AGENTS.md — Westchester Rentals (`westchester-rentals`)

## 1. Project Overview & Domain Context
`westchester-rentals` is a luxury apartment tracking, dual-reviewer evaluation, and automated web-scraping application built for **Zachary** (`Zach`) and **Ima** (`Ima`).

### Core Search Criteria
- **Target Geography**: Westchester County, NY (`New Rochelle`, `White Plains`, `Yonkers`, `Mount Vernon`, `Mamaroneck`, `Harrison`)
- **Target Layouts**: 2-Bedroom apartments (`2BR / 2BA`, `2BR / 1BA`, `2 Bedroom`)
- **Move-In Window**: **April 15 – April 30, 2027** (tracking broader April 2027 availability)
- **Pet Requirement**: Cat-friendly (`Cats allowed` — accommodating **2 cats**)
- **Commute Priority**: Walking proximity (`walk_time_minutes`) to Metro-North stations across the `New Haven Line`, `Harlem Line`, and `Hudson Line` and peak commute duration (`peak_commute_minutes`) to Grand Central Terminal.

---

## 2. Directory Structure

```text
westchester-rentals/
├── AGENTS.md                        # Architecture & engineering guidelines for AI agents
├── .env.example                     # Template for required Firebase environment variables
├── package.json                     # Next.js 15 + React 19 + Tailwind v4 + Firebase + Lucide
├── tsconfig.json                    # TypeScript configuration (@/* -> ./src/*)
├── src/
│   ├── app/                         # Next.js App Router pages and layouts
│   │   ├── globals.css              # Tailwind CSS v4 styles and theme variables
│   │   ├── layout.tsx               # Root application layout
│   │   └── page.tsx                 # Interactive dashboard, filters, building & unit tracker
│   ├── components/                  # Interactive UI components
│   │   ├── FilterBar.tsx            # Multi-city, line, walk-time slider & April window filters
│   │   ├── BuildingCard.tsx         # Building details, commute badges, pet policy & fees
│   │   ├── BuildingGrid.tsx         # Responsive grid of filtered luxury properties
│   │   ├── DualEvaluationWidget.tsx # Zach & Ima 1-5 rating, status, notes & mutual shortlist
│   │   └── UnitCard.tsx             # Unit pricing, April window badge & embedded evaluation UI
│   ├── data/
│   │   └── seed-buildings.ts        # Target 10 Westchester buildings & sample 2BR units
│   ├── lib/
│   │   └── firebase.ts              # Typed Firebase/Firestore client initialization
│   ├── scripts/
│   │   └── seed-firestore.ts        # Standalone Firestore buildings seeder (run via npx tsx)
│   └── types/
│       └── database.ts              # Firestore document interfaces (Building, Unit, Evaluation)
└── scraper/
    ├── requirements.txt             # Python dependencies (httpx, playwright, bs4, pydantic, firebase-admin)
    ├── config.py                    # Structured registry of buildings, engines, and search filters
    ├── notifier.py                  # Discord & Telegram webhook alert dispatcher (0.5s rate-limit pacing)
    ├── runner.py                    # Orchestration, Firestore diff pipeline & CLI entrypoint
    ├── serviceAccountKey.json       # Firebase Admin service account key (gitignored)
    └── engines/
        ├── __init__.py              # BaseScraperEngine ABC, date/currency parsers & Firestore merge-upsert
        ├── rentcafe.py              # RentCafeEngine (360 Huguenot, Stella, 3THIRTY3, The Continuum, Sawyer Place)
        ├── realpage.py              # RealPageEngine (The Millennia, The Mason Mamaroneck)
        ├── bozzuto_avalon.py        # BozzutoEngine (Two Clinton Park) & AvalonEngine (Avalon Harrison)
        └── generic_dom.py           # GenericDomEngine Playwright fallback (25 North Lex)
```

---

## 3. Environment Variable & Credential Requirements

1. Create `.env.local` in the project root with:
   - `NEXT_PUBLIC_FIREBASE_API_KEY`
   - `NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN`
   - `NEXT_PUBLIC_FIREBASE_PROJECT_ID`
   - `NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET`
   - `NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID`
   - `NEXT_PUBLIC_FIREBASE_APP_ID`
   - `NEXT_PUBLIC_FIREBASE_MEASUREMENT_ID`
2. Place the Firebase Admin service account key at `scraper/serviceAccountKey.json` (gitignored).

---

## 4. Firestore Data Model & Scraper Standards

1. **`buildings` Collection**:
   - Document ID: `building.slug` (e.g., `360-huguenot`, `the-millennia`).
   - Seeded via `npm run seed:firestore` (`npx tsx src/scripts/seed-firestore.ts`).
2. **`units` Collection**:
   - Deterministic Document ID: `{building_slug}_{unit_number}`.
   - Contains unit attributes (`layout`, `sqft`, `rent_monthly`, `net_effective_rent`, `available_date`, `is_active`, `direct_url`) and an embedded `evaluations` map (`evaluations.zach` and `evaluations.ima`).
   - **Critical Scraper Rule**: When upserting scraped units via `.collection('units').document(doc_id).set(data, merge=True)`, the scraper payload **must omit the `evaluations` key** so existing reviews from Zach and Ima are never overwritten.
