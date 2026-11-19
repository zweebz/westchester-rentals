# AGENTS.md: Westchester Rentals (westchester-rentals)

## 1. Project Overview & Domain Context
`westchester-rentals` is an automated luxury apartment tracker, dual-reviewer evaluation dashboard, and diff-alerting pipeline built for **Zachary** (`Zach`) and **Ima** (`Ima`).

### Core Search Criteria
- **Target Geography**: Westchester County, NY (New Rochelle, White Plains, Yonkers, Mount Vernon, Mamaroneck, Harrison)
- **Target Layouts**: Strictly 2-Bedroom apartments (2BR / 2BA, 2BR / 1BA, 2 Bedroom)
- **Target Move-In Window**: **April 15 - April 30, 2027** (`TARGET_WINDOW_MATCH`)
- **Pet Policy**: Must accommodate 2 cats (`Cats allowed`)
- **Commute Priority**: Walking proximity (`walk_time_minutes`) to Metro-North stations across the New Haven Line, Harlem Line, and Hudson Line, and express travel duration (`peak_commute_minutes`) to Grand Central Terminal (GCT).

---

## 2. Directory Structure

```text
westchester-rentals/
├── .github/
│   └── workflows/
│       └── scrape_cron.yml          # GitHub Actions 6-hour cron workflow (0 */6 * * *)
├── AGENTS.md                        # Architecture & engineering guidelines for AI agents
├── .env.example                     # Environment template (Firebase, SMTP, alerting)
├── .env.local                       # Local secrets (gitignored)
├── package.json                     # Next.js 15 + React 19 + Tailwind v4 + Firebase
├── tsconfig.json                    # TypeScript configuration (@/* -> ./src/*)
├── start-dev.bat                    # One-click desktop launcher (Next.js + Chrome)
├── shared/
│   └── buildings.json               # Single source of truth for all 22 tracked luxury buildings
├── src/
│   ├── app/                         # Next.js App Router
│   │   ├── globals.css              # Tailwind CSS v4 variables and custom styles
│   │   ├── layout.tsx               # Root layout
│   │   ├── page.tsx                 # Real-time dashboard, interactive filters & unit tracker
│   │   └── tour/
│   │       └── [unitId]/            # Mobile touch-first walkthrough scorecard route
│   ├── components/                  # React UI components
│   │   ├── FilterBar.tsx            # Multi-city, line, walk-time slider & April window toggle
│   │   ├── BuildingCard.tsx         # Commute badges, pet policy, fees, and unit counts
│   │   ├── BuildingGrid.tsx         # Responsive grid of luxury properties
│   │   ├── BuildingsMapView.tsx     # Interactive Google Maps view of properties
│   │   ├── DualEvaluationWidget.tsx # Zach & Ima 1-5 rating, status, notes & Mutual Shortlist
│   │   ├── FavoriteStarButton.tsx   # Building favorite toggle button
│   │   ├── PriceHistorySparkline.tsx # Unit rent trend SVG sparkline & expandable history
│   │   ├── SortControls.tsx         # Sort field & direction controls
│   │   └── UnitCard.tsx             # Pricing, concession notes, April badge & embedded review UI
│   ├── data/
│   │   └── seed-buildings.ts        # Imports shared/buildings.json for SEED_BUILDINGS + seed units
│   ├── lib/
│   │   ├── firebase.ts              # Client-side typed Firebase/Firestore initialization
│   │   ├── pricing.ts               # Sort comparators, net effective, fee totals & price trends
│   │   └── scoring.ts               # 100-point rubric, veto gates, consensus tier engine
│   ├── scripts/
│   │   └── seed-firestore.ts        # Standalone Firestore seeder (npx tsx src/scripts/seed-firestore.ts)
│   └── types/
│       └── database.ts              # TypeScript models (Building, Unit, PriceHistoryEntry, DualEvaluation)
└── scraper/
    ├── requirements.txt             # Python dependencies (httpx, playwright, bs4, firebase-admin)
    ├── config.py                    # Loads shared/buildings.json into validated BuildingTarget registry
    ├── geo.py                       # Google Geocoding & Street View metadata enrichment
    ├── notifier.py                  # Dual-recipient HTML email dispatcher via smtplib STARTTLS
    ├── places.py                    # Google Places rating & review enrichment
    ├── routes.py                    # Google Routes walk & GCT/office commute enrichment
    ├── runner.py                    # Orchestrator, Firestore diff & price_history engine, CLI entrypoint
    ├── serviceAccountKey.json       # Firebase Admin service account key (gitignored)
    └── engines/
        ├── __init__.py              # BaseScraperEngine, parse_available_date, fetch_sightmap_units
        ├── rentcafe.py              # RentCafeEngine + SightMap (360 Huguenot, Stella, 3THIRTY3, The Continuum, Sawyer Place)
        ├── realpage.py              # RealPageEngine + SightMap (The Millennia, The Mason Mamaroneck)
        ├── bozzuto_avalon.py        # BozzutoEngine (Two Clinton Park) & AvalonEngine (Avalon Harrison Next.js API)
        └── generic_dom.py           # GenericDomEngine / Playwright fallback (25 North Lex)
```

---

## 3. Environment Variable & Secret Architecture

### Local Development (`.env.local`)

Create `.env.local` in the project root:

```env
# Client-Side Firebase Configuration (Next.js Dashboard)
NEXT_PUBLIC_FIREBASE_API_KEY=your-api-key
NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN=your-project-id.firebaseapp.com
NEXT_PUBLIC_FIREBASE_PROJECT_ID=your-project-id
NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET=your-project-id.firebasestorage.app
NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID=your-messaging-sender-id
NEXT_PUBLIC_FIREBASE_APP_ID=your-app-id
NEXT_PUBLIC_FIREBASE_MEASUREMENT_ID=your-measurement-id

# Local Scraper Credentials
GOOGLE_APPLICATION_CREDENTIALS=scraper/serviceAccountKey.json

# SMTP Email Alert Credentials (Optional locally, required for live email alerts)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=zachary.zweibel@gmail.com
SMTP_PASS=your-16-char-app-password
ALERT_RECIPIENTS=zachary.zweibel@gmail.com,iottoduring@gmail.com

# Optional Real-Time Webhook Alerting
DISCORD_WEBHOOK_URL=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

### GitHub Actions CI/CD Secrets

Configured in GitHub repository secrets for the 6-hour automated scraper cron (`.github/workflows/scrape_cron.yml`):

- `GCP_SERVICE_ACCOUNT_KEY`: Base64-encoded or raw JSON Google Cloud service account key with Firestore read/write permissions.
- `SMTP_USER`: Gmail / SMTP sender username (`zachary.zweibel@gmail.com`).
- `SMTP_PASS`: 16-character Google App Password (never use personal password).
- `ALERT_RECIPIENTS`: Comma-separated alert recipients (`zachary.zweibel@gmail.com,iottoduring@gmail.com`).
- `DISCORD_WEBHOOK_URL`: Discord channel webhook URL (optional).
- `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID`: Telegram notification credentials (optional).

> [!SECURITY]
> **Credential Lifecycle**: The GitHub Actions runner dynamically writes `scraper/serviceAccountKey.json` during execution and unconditionally removes it (`rm -f scraper/serviceAccountKey.json`) in the cleanup step. Service account keys and SMTP passwords must **never** be committed to version control.

---

## 4. Phase 3 Scraper Engine & SightMap Architecture

The scraper pipeline orchestrates **22** luxury properties across Westchester County—defined in `shared/buildings.json` as the single source of truth—via specialized engines subclassed from `BaseScraperEngine` (`scraper/engines/__init__.py`).

### Target Building & Engine Registry

| Building Slug | Property Name | City | Engine Type | Transit & Line | Walk / Express GCT |
| --- | --- | --- | --- | --- | --- |
| `360-huguenot` | 360 Huguenot | New Rochelle | `RentCafeEngine` | New Rochelle (New Haven) | 5m walk / 33m GCT |
| `the-millennia` | The Millennia | New Rochelle | `RealPageEngine` | New Rochelle (New Haven) | 7m walk / 33m GCT |
| `stella-new-rochelle` | Stella | New Rochelle | `RentCafeEngine` | New Rochelle (New Haven) | 4m walk / 33m GCT |
| `one-clinton-park` | One Clinton Park | New Rochelle | `BozzutoEngine` | New Rochelle (New Haven) | 7m walk / 33m GCT |
| `two-clinton-park` | Two Clinton Park | New Rochelle | `BozzutoEngine` | New Rochelle (New Haven) | 6m walk / 33m GCT |
| `3thirty3` | 3THIRTY3 | New Rochelle | `RentCafeEngine` | New Rochelle (New Haven) | 6m walk / 33m GCT |
| `encore-new-rochelle` | Encore | New Rochelle | `RentCafeEngine` | New Rochelle (New Haven) | 6m walk / 33m GCT |
| `the-alary` | The Alary | New Rochelle | `GenericDomEngine` | New Rochelle (New Haven) | 6m walk / 33m GCT |
| `modera-new-rochelle` | Modera New Rochelle | New Rochelle | `GenericDomEngine` | New Rochelle (New Haven) | 7m walk / 33m GCT |
| `allen-modern` | Allen Modern Apartments | New Rochelle | `RentCafeEngine` | New Rochelle (New Haven) | 3m walk / 33m GCT |
| `the-rockwell` | The Rockwell | New Rochelle | `RealPageEngine` | New Rochelle (New Haven) | 10m walk / 33m GCT |
| `the-illustrator` | The Illustrator | New Rochelle | `RealPageEngine` | New Rochelle (New Haven) | 11m walk / 33m GCT |
| `the-huguenot` | The Huguenot | New Rochelle | `GenericDomEngine` | New Rochelle (New Haven) | 5m walk / 33m GCT |
| `the-standard-new-rochelle` | The Standard | New Rochelle | `RentCafeEngine` | New Rochelle (New Haven) | 4m walk / 33m GCT |
| `skyline-new-rochelle` | Skyline New Rochelle | New Rochelle | `RentCafeEngine` | New Rochelle (New Haven) | 5m walk / 33m GCT |
| `shearwood-station` | Shearwood Station | New Rochelle | `RentCafeEngine` | New Rochelle (New Haven) | 4m walk / 33m GCT |
| `the-continuum` | The Continuum | White Plains | `RentCafeEngine` | White Plains (Harlem) | 3m walk / 35m GCT |
| `25-north-lex` | 25 North Lex | White Plains | `GenericDomEngine` | White Plains (Harlem) | 2m walk / 35m GCT |
| `sawyer-place` | Sawyer Place | Yonkers | `RentCafeEngine` | Yonkers (Hudson) | 5m walk / 31m GCT |
| `avalon-harrison` | Avalon Harrison | Harrison | `AvalonEngine` | Harrison (New Haven) | 1m walk / 40m GCT |
| `the-mason-mamaroneck` | The Mason Mamaroneck | Mamaroneck | `RentCafeEngine` | Mamaroneck (New Haven) | 8m walk / 38m GCT |
| `the-leaf-new-rochelle` | The Leaf | New Rochelle | `RealPageEngine` | New Rochelle (New Haven) | 4m walk / 33m GCT |

### Engrain SightMap REST API Ingestion (`fetch_sightmap_units`)

Many luxury communities (e.g. 360 Huguenot, Stella, The Millennia) embed interactive Engrain SightMap floor plans. `fetch_sightmap_units`:

1. Detects SightMap embed IDs via iframe `src`, script tags, or JSON configuration strings (`sightmap.com/embed/<id>`).
2. Retrieves the runtime configuration from `window.__APP_CONFIG__` to resolve the direct REST API endpoint (`https://sightmap.com/app/api/v1/...`).
3. Fetches live floorplans and unit arrays directly from the API, filtering strictly to 2-bedroom floorplans (`bedroom_count == 2`), and normalizes unit pricing, square footage, and availability dates.

### Date Normalization Guardrail (`parse_available_date`)

- Tokens indicating immediate availability (`"Available Now"`, `"Immediate"`, `"Now"`, `"Vacant"`, empty, or null) are normalized to **today's date** (`date.today()`), guaranteeing they are recognized as active current inventory without falsely triggering the April 2027 window alert.
- ISO 8601 timestamps, textual month formats (`"May 1, 2027"`, `"04/20/2027"`), and standard date representations are resiliently parsed.

---

## 5. Diff Detection & Dual-Recipient SMTP Alerting Pipeline

The orchestration runner (`scraper/runner.py`) tracks state transitions between scrape runs by querying Firestore and dispatching rich HTML notifications.

### Diff Event Classification

1. `IS_NEW`: Listing is newly discovered in Firestore or was previously marked `is_active = False`.
2. `PRICE_DROP`: Listing's `rent_monthly` is lower than the recorded `previous_rent` in Firestore.
3. `TARGET_WINDOW_MATCH`: Listing's `available_date` falls squarely inside **April 15 - April 30, 2027** (`SEARCH_CRITERIA.move_in_window_start` to `move_in_window_end`).

### Dual-Recipient SMTP Email Dispatcher (`EmailNotifier`)

Dispatches branded, responsive HTML alert cards to both **Zachary** (`zachary.zweibel@gmail.com`) and **Ima** (`iottoduring@gmail.com`) using Python's standard library `smtplib`:

- **Connection**: SMTP with `STARTTLS` over port `587` (`smtp.gmail.com`).
- **Pacing Delay**: Enforces a strict **0.5-second pacing delay** between outgoing messages (`EMAIL_PACING_DELAY_SECONDS = 0.5`) to eliminate provider throttling.
- **Visual Design**:
  - Prominent emerald gradient banner (`#059669` -> `#10b981`) highlighting `Target Move-In Window Match: April 15 - 30, 2027`.
  - Crimson price drop badge with exact reduction amount (`Price Drop: was $X/mo (-$Y)`).
  - Transit cards detailing walking minutes, Metro-North line, and peak express commute time to Grand Central Terminal.
  - Call-to-action button linking directly to the building's floorplan/application URL (`direct_url`).
  - High-deliverability MIME `multipart/alternative` structure containing both clean HTML and plaintext fallback.

### Secondary Webhook Dispatcher (`WebhookNotifier`)

Dispatches formatted Discord embed cards and Telegram HTML notifications with 0.5-second pacing between webhook calls to prevent HTTP 429 rate limits.

---

## 6. Firestore Data Model & Dual Review Preservation

### Collections

1. **`buildings` Collection**: Document ID is `building.slug` (e.g. `360-huguenot`). Seeded via `npx tsx src/scripts/seed-firestore.ts`.
2. **`units` Collection**: Deterministic Document ID is `{building_slug}_{unit_number}` (e.g. `360-huguenot_4B`).

### Dual-Reviewer Evaluation Model

Zach and Ima maintain independent evaluations on any 2BR unit:

```typescript
interface PriceHistoryEntry {
  date: string;                       // ISO date string (YYYY-MM-DD)
  rent_monthly: number;
  net_effective_rent?: number | null;
  available_date?: string | null;
}

interface Unit {
  id: string;                         // "{building_slug}_{unit_number}"
  building_slug: string;
  unit_number: string;
  layout: string;                     // e.g. "2BR / 2BA"
  bedrooms: number;
  bathrooms: number;
  sqft: number | null;
  rent_monthly: number | null;
  gross_rent?: number | null;
  net_effective_rent: number | null;
  concession_notes?: string | null;
  available_date: string | null;      // ISO string "YYYY-MM-DD"
  is_active: boolean;
  direct_url: string;
  first_seen_at?: string | null;
  last_scraped_at?: string | null;
  last_seen_at?: string | null;
  price_history?: PriceHistoryEntry[];
  dualEvaluation?: DualEvaluation;
  evaluations?: {
    zach?: ReviewerEvaluation;
    ima?: ReviewerEvaluation;
  };
}

interface ReviewerEvaluation {
  rating: number;                     // 1 to 5 stars
  status: "Shortlist" | "Tour Requested" | "Toured" | "Applied" | "Rejected";
  notes: string;
  updated_at: string;                 // ISO UTC string
}
```

> [!CRITICAL]
> **Dual Review & Historical Data Preservation Rule**: When the automated scraper updates units via `doc_ref.set(payload, merge=True)`, `ingest_building_units_to_firestore` appends price/availability changes to `price_history` (deduplicating unchanged consecutive runs) and preserves `first_seen_at`, while the upsert payload **must strictly omit or pop the `evaluations` and `dualEvaluation` keys** (`payload.pop("evaluations", None)`, `payload.pop("dualEvaluation", None)`). Existing reviews, ratings, and notes submitted by Zach and Ima must never be overwritten or erased by automated scraping passes.

---

## 7. Strict Operational & Data Integrity Guardrails

1. **Live Portal Scraping Only (Zero Synthetic Data)**:
   - All apartment listings must originate from live DOM/API parsing of property portals or Engrain SightMap endpoints.
   - Never inject synthetic, mocked, or baseline units into Firestore. If no 2BR units are available on a live portal, the scraper reports 0 units.
2. **Transient Portal Outage Safety Guard**:
   - Delisted units are only marked `is_active = False` if the scraper successfully parses at least 1 unit (`len(scraped_units) >= 1`) for that property in the current run.
   - If a property portal is temporarily unreachable or returns 0 units, all previously active listings in Firestore are preserved to prevent transient outages from wiping valid listings.
3. **Dry-Run Execution Mode**:
   - Running `python -m scraper.runner --dry-run` performs full end-to-end live scraping, parses SightMap endpoints, evaluates diffs, and logs a formatted ASCII summary table without writing to Firestore or dispatching live emails/webhooks.
   - Single building isolation: `python -m scraper.runner --building <slug> --dry-run`.
4. **Desktop Launcher Convenience**:
   - `start-dev.bat` provides one-click startup: boots Next.js on `localhost:3000` and automatically opens Google Chrome.

---

## 8. Automatic Git Commit & Version Control Protocol

### Default Commit-on-Completion Policy
Unless the user explicitly states otherwise (e.g., "do not commit", "draft only", "hold commits", "wip"), the AI agent must automatically stage and commit all modified, created, and deleted files upon completing a task or feature.

### Execution Guardrails
1. **Pre-Commit Verification**: Run verification commands (`npx tsc --noEmit` and `npm run build` for Next.js; `python -m scraper.runner --dry-run` for scraper changes) before committing. Never commit broken builds, unresolved merge conflicts, or failing type checks.
2. **Conventional Commit Semantics**: Write clear, descriptive commit messages matching standard conventions:
   - `feat:` New features, scoring rubrics, components, routes, or scrapers
   - `fix:` Bug fixes, calculation adjustments, parsing corrections
   - `refactor:` Code restructuring without logic or UI changes
   - `perf:` Performance improvements or query optimizations
   - `docs:` Documentation, plan artifacts, or walkthrough logs
   - `chore:` Dependency bumps, environment configs, or build scripts
3. **Zero-Secret Staging Filter**: Never stage or commit sensitive configuration files or keys:
   - `.env.local`
   - `scraper/serviceAccountKey.json`
   - Any token, password, or credential file
4. **Clean Status Reporting**: Report the committed SHA hash and commit message in the response summary after the commit executes.
