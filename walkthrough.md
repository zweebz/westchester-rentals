# Apartment Evaluation Framework & Mobile Tour View Walkthrough

## Summary of Accomplishments
We have designed and deployed the complete **Dual-Reviewer Apartment Evaluation Framework** for **Zachary** and **Ima** in `westchester-rentals`. This provides a non-negotiable veto filter and a 100-point rubric with real-time consensus calculations, touch-first mobile walkthroughs, and computed sorting.

---

## Key Features Implemented

### 1. Pre-Score Veto Gates (`Step 1`)
Five non-negotiable threshold gates bypass the scoring rubric and immediately archive a unit to **Disqualified / Tier 4 (Cut / Pass)**:
- **Pet Policy & Pet Feasibility:** Restricts cats, exorbitant deposits, or lack of floor-plan space for two litter boxes away from kitchen prep / dining zones.
- **Hard Budget Cap:** All-in monthly cost (base rent, parking, amenity fees, pet rent) exceeds maximum ceiling.
- **Severe Rail / Street Acoustic Leakage:** Unmitigated train horn, track squeal, or truck decibels audible in the closed master bedroom.
- **Laundry Deficiency:** Absence of in-unit washer and dryer.
- **Primary Bedroom Dimension Failure:** Inability to fit a king bed, two nightstands, and maintain full closet door swing clearance.

> [!TIP]
> **Veto Reversibility & Data Preservation**: Tripping a veto gate disables the scoring sliders but safely preserves all previously entered point values in state. If untoggled, scores restore instantly without re-entry.

---

### 2. 100-Point Weighted Scoring Rubric (`Step 2`)
Five core pillars totaling 100 points:
1. **Transit & Commute Friction (25 Pts)**: Station walk time ($\le 5\text{m}: 10\text{ pts}$, $6-10\text{m}: 7\text{ pts}$, $11-15\text{m}: 4\text{ pts}$), express commute to GCT in $\le 35\text{m}$ (8 pts), pedestrian corridor quality (4 pts), elevator garage access (3 pts).
2. **Usable Layout & Storage Ergonomics (25 Pts)**: Secondary bedroom dual-desk office utility (9 pts), storage & closet capacity + basement cage (6 pts), kitchen prep flow with $\ge 6\text{ ft}$ continuous counter (6 pts), living room 11-foot geometry (4 pts).
3. **In-Unit Environmental Quality & Noise Control (20 Pts)**: Concrete slab acoustic isolation (8 pts), central ducted HVAC vs PTAC (5 pts), South/West daylight exposure (4 pts), positive ventilation & odor seal (3 pts).
4. **Total Financial Reality & Net Value (15 Pts)**: Net effective within budget (7 pts), capped add-ons ($\le \$200$ parking, $\le \$75$ pet, $\le \$750/\text{yr}$ amenity) (5 pts), concession & lease flexibility (3 pts).
5. **Building Operations & Everyday Amenities (15 Pts)**: Cat window perches & feeding utility (5 pts), package room & cold grocery storage (4 pts), vertical transit & freight elevators (3 pts), gym & bike room (3 pts).

---

### 3. Dual-Reviewer Consensus Engine (`Step 3`)
- Independent ratings for **Zach** (`reviewer1`) and **Ima** (`reviewer2`).
- **Composite Score**: $\frac{\text{Zach Score} + \text{Ima Score}}{2}$
- **Divergence Delta ($\Delta$)**: $|\text{Zach Score} - \text{Ima Score}|$
- **Evaluation Lifecycle**:
  - `single_completed`: Renders `Zach Scored (86/100) · Awaiting Ima` without generating artificial composites from unentered zeros.
  - `consensus_ready`: Triggers full composite synthesis and tier classification:

| Consensus Tier | Composite Score | Divergence Delta ($\Delta$) | Action Protocol |
| :--- | :--- | :--- | :--- |
| **Tier 1: Top Contender** | $\ge 85$ | $\le 8$ Points | Shortlist immediately; monitor daily price drops and prepare application documents. |
| **Tier 2: Solid Backup** | $75 - 84.99$ | $\le 8$ Points | Retain on active tracker; viable if top contender falls through or offers deep concessions. |
| **Tier 3: Split Decision** | $\ge 75$ | $> 8$ Points | High friction unit. Review category deltas to isolate the disagreement. |
| **Tier 4: Cut / Pass** | $< 75$ | Any (or Veto Tripped) | Archive to historical reference; remove from active monitoring. |

---

### 4. Computed Sorting Comparators in `pricing.ts`
- **`composite_desc` ("Scorecard: Highest Composite")**:
  1. Primary: Consensus-ready units ordered by composite score descending.
  2. Secondary: Single-completed units ordered by the single reviewer's score.
  3. Tertiary: Unscored units ordered by lowest gross rent.
  4. Bottom: Veto-tripped / Disqualified units.
- **`delta_asc` ("Scorecard: Lowest Divergence (Δ)")**:
  1. Primary: Consensus-ready units ordered by lowest divergence delta ($\Delta$).
  2. Secondary: Tie-break by highest composite score.
  3. Bottom: Single-scored, unscored, and vetoed units.

---

### 5. Next.js 15 Mobile Tour Walkthrough Route (`/tour/[unitId]`)
- **Asynchronous Route Parameter**: Wrapped via Next.js 15's Promise `params`:
  ```typescript
  export default async function TourPage({ params }: { params: Promise<{ unitId: string }> }) {
    const { unitId } = await params;
    return <TourWalkthroughClient unitId={unitId} />;
  }
  ```
- **Touch-First UX**:
  - Sticky mobile header with building transit badges and direct portal links.
  - One-tap reviewer switcher between Zach and Ima with live totals.
  - Interactive veto switches with warning alerts and rubric bypass indicators.
  - 5 tactile range sliders with sub-criteria accordion drawers for point justification.
  - Freeform qualitative tour notes textarea.
  - Live consensus synthesis grid with pillar-by-pillar divergence deltas.
  - Fixed bottom action bar with dual-persistence (Cloud Firestore + offline `localStorage`).

---

## Verification & Validation Results

### 1. Static Typecheck & Next.js Build
```powershell
npx tsc --noEmit
# Exit Code: 0 (Zero errors)

npm run build
# Exit Code: 0 (Zero warnings, Zero errors)
# Route (app):
# ┌ ○ /              9.48 kB   276 kB
# ├ ○ /_not-found      993 B   104 kB
# └ ƒ /tour/[unitId] 6.67 kB   273 kB
```

### 2. Scraper Compatibility
```powershell
python -m scraper.runner --dry-run
# Exit Code: 0 (65 live 2BR units scraped across Westchester properties)
```

### 3. Seeded Realistic Test Units
- **`360-huguenot_4B`**: Tier 1: Top Contender (Composite: 91.5 / 100, $\Delta: 3.0$ pts)
- **`stella-new-rochelle_1804`**: Tier 1: Top Contender (Composite: 89.0 / 100, $\Delta: 2.0$ pts)
- **`25-north-lex_1112`**: Tier 1: Top Contender (Composite: 87.5 / 100, $\Delta: 3.0$ pts)
- **`the-continuum_2102`**: Tier 3: Split Decision (Composite: 83.5 / 100, $\Delta: 13.0$ pts)
- **`sawyer-place_908`**: Tier 2: Solid Backup (Composite: 79.5 / 100, $\Delta: 5.0$ pts)
- **`the-millennia_609`**: In Progress (Zach Scored 83/100 · Awaiting Ima)
- **`avalon-harrison_314`**: Disqualified / Archived (Budget Cap Veto Tripped)
