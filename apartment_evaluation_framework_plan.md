# Apartment Evaluation Framework Implementation Plan

## Goal Description
Implement an end-to-end, dual-reviewer apartment evaluation framework for Zachary and Ima in `westchester-rentals`. The framework enforces:
1. **Pre-Score Veto Gates**: 5 non-negotiable threshold gates (Pet Policy, Hard Budget Cap, Rail/Street Acoustic Leakage, Laundry Deficiency, Primary Bedroom Dimensions) that immediately archive disqualified units.
2. **100-Point Weighted Scoring Rubric**: 5 pillars totaling 100 points (Transit & Commute: 25, Usable Layout & Storage: 25, Environmental Quality & Noise: 20, Total Financial Reality: 15, Building Operations & Amenities: 15).
3. **Dual-Reviewer Consensus Engine**: Mathematical synthesis calculating Composite Score, Divergence Delta ($\Delta$), and 4-tier action protocols (Top Contender, Solid Backup, Split Decision, Archived).
4. **Computed Sorting Comparators**: Listing board ordering by `composite_desc` (highest mutual score) and `delta_asc` (greatest alignment).
5. **Mobile Tour Walkthrough Route**: Dedicated mobile-first screen (`/tour/[unitId]`) with 5 tactile sliders, veto toggles, rubric inspection accordions, and dual-cache persistence (Cloud Firestore + offline `localStorage`).

---

## User Review Required

> [!IMPORTANT]
> **Reviewer Mapping Alignment**: In `westchester-rentals`, the two partners are **Zachary** (`zach`) and **Ima** (`ima`). In the proposed schema, `reviewer1` maps to Zach and `reviewer2` maps to Ima, ensuring both standard `reviewer1`/`reviewer2` property access and explicit Zach/Ima UI labeling.
>
> **Consensus Tier Boundaries**:
> - **Tier 1: Top Contender**: Composite Score $\ge 85$ and Divergence Delta $\Delta \le 8$
> - **Tier 2: Solid Backup**: Composite Score $75 - 84.99$ and Divergence Delta $\Delta \le 8$
> - **Tier 3: Split Decision**: Composite Score $\ge 75$ and Divergence Delta $\Delta > 8$ (capturing any score divergence $> 8$ pts among units scoring $\ge 75$)
> - **Tier 4: Cut / Pass (Archived)**: Composite Score $< 75$ OR any active Pre-Score Veto gate.

---

## Architecture Diagram

```mermaid
flowchart TD
    A[Unit Tour Walkthrough] --> B{Pre-Score Veto Gates Check}
    B -- Tripped --> C[Status: Disqualified / Tier 4 Archived]
    B -- Cleared --> D[100-Point 5-Pillar Scorecard]
    
    subgraph P1 [Pillar Breakdown]
        D --> E1["Transit & Commute Friction (25 Pts)"]
        D --> E2["Usable Layout & Storage (25 Pts)"]
        D --> E3["In-Unit Environmental Quality (20 Pts)"]
        D --> E4["Financial Reality & Net Value (15 Pts)"]
        D --> E5["Building Operations & Amenities (15 Pts)"]
    end
    
    E1 & E2 & E3 & E4 & E5 --> F[Zach & Ima Independent Ratings]
    F --> G[Dual-Reviewer Consensus Engine]
    G --> H[Composite Score = Rev1 + Rev2 / 2]
    G --> I[Divergence Delta = |Rev1 - Rev2|]
    
    H & I --> J{Consensus Tier Matrix}
    J -- "Score >= 85 & Delta <= 8" --> T1[Tier 1: Top Contender]
    J -- "Score 75-84.99 & Delta <= 8" --> T2[Tier 2: Solid Backup]
    J -- "Score >= 75 & Delta > 8" --> T3[Tier 3: Split Decision]
    J -- "Score < 75 or Veto" --> T4[Tier 4: Cut / Pass]
    
    T1 & T2 & T3 & T4 --> K[Firestore & Offline Storage]
    K --> L[Dashboard: Sort by composite_desc & delta_asc]
```

---

## Proposed Changes

### Core Types & Data Models

#### [MODIFY] `src/types/database.ts`
- Add `VetoGateKey` and `VETO_GATES` definitions.
- Define `ScoringBreakdown` interface:
  ```typescript
  export interface ScoringBreakdown {
    commute: number;       // max 25
    layout: number;        // max 25
    environmental: number; // max 20
    financial: number;     // max 15
    operations: number;    // max 15
    notes?: string;
    vetoTriggered?: boolean;
    vetoReason?: string;
    updated_at?: string;
  }
  ```
- Define `ConsensusTier` and `DualEvaluation` interface:
  ```typescript
  export type ConsensusTier =
    | "Top Contender"
    | "Solid Backup"
    | "Split Decision"
    | "Archived";

  export interface DualEvaluation {
    reviewer1: ScoringBreakdown; // Zach
    reviewer2: ScoringBreakdown; // Ima
    compositeScore: number;
    divergenceDelta: number;
    tier: ConsensusTier;
    vetoTriggered?: boolean;
    vetoReason?: string;
    updated_at?: string;
  }
  ```
- Update `Unit` and alias `ApartmentUnit = Unit` to include `dualEvaluation?: DualEvaluation`.
- Extend `UnitSortOption` with `"composite_desc" | "delta_asc"`.

---

### Scoring Engine & Persistence Utilities

#### [NEW] `src/lib/scoring.ts`
- Point weights constants:
  ```typescript
  export const SCORING_MAX_POINTS = {
    commute: 25,
    layout: 25,
    environmental: 20,
    financial: 15,
    operations: 15,
  } as const;
  ```
- Full sub-pillar criteria definitions for UI guidance accordions (walk times, HVAC ducted vs PTAC, prep counter length, cat window sills, etc.).
- `calculateReviewerTotal(breakdown: Partial<ScoringBreakdown>): number`
- `determineConsensusTier(score1: number, score2: number, vetoTriggered?: boolean): { compositeScore: number; divergenceDelta: number; tier: ConsensusTier }`
- `buildDualEvaluation(rev1: ScoringBreakdown, rev2: ScoringBreakdown): DualEvaluation`
- Offline-resilient storage synchronizer:
  - Writes to Cloud Firestore `units/{unitId}` via `setDoc(..., { merge: true })`
  - Automatically saves to `localStorage` (`westchester_evaluations_{unitId}`) for subterranean garage / elevator tour resilience.

---

### Pricing & Sorting Enhancements

#### [MODIFY] `src/lib/pricing.ts`
- Add sort options to `SORT_OPTIONS`:
  - `{ label: "Scorecard: Highest Composite", value: "composite_desc" }`
  - `{ label: "Scorecard: Lowest Divergence (Δ)", value: "delta_asc" }`
- Update `sortUnits()` implementation:
  - `composite_desc`: Primary by `dualEvaluation.compositeScore` descending; secondary by lowest divergence delta; tertiary by gross rent. Unscored and vetoed units sort to the bottom.
  - `delta_asc`: Primary by `dualEvaluation.divergenceDelta` ascending; secondary by highest composite score; tertiary by gross rent. Unscored and vetoed units sort to the bottom.

---

### Dashboard & Listing Cards

#### [MODIFY] `src/components/UnitCard.tsx`
- Render evaluation badge when unit has `dualEvaluation`:
  - Tier pill with status color (Emerald for Tier 1, Sky for Tier 2, Amber for Tier 3, Rose for Veto/Disqualified).
  - Score summary: `Composite: X/100 · Δ Y pts`.
- Add prominent CTA button: `Tour Scorecard` / `Score Unit` linking directly to `/tour/[unitId]`.

#### [MODIFY] `src/components/FilterBar.tsx`
- Reflect the new sort options in the sorting dropdown.
- Add an optional quick toggle/filter for "Consensus Tiers" (All, Top Contenders, Solid Backups, Exclude Disqualified).

#### [MODIFY] `src/data/seed-buildings.ts`
- Populate initial realistic `dualEvaluation` data for a selection of seed units (e.g., 360 Huguenot Unit #4B as Top Contender, 25 North Lex Unit #1112 as Top Contender, Sawyer Place as Solid Backup, and a sample Veto Disqualified unit) so the sorting and consensus display are immediately demonstrable without manual setup.

---

### Mobile-Optimized Walkthrough Route

#### [NEW] `src/app/tour/[unitId]/page.tsx`
A dedicated mobile-first route optimized for live walkthroughs:
- **Mobile Header**: Unit ID, building name, transit badges (walk time, GCT peak commute), and quick link back to dashboard.
- **Reviewer Selector Switch**: Seamless one-tap toggle between "Zach" and "Ima" to record scores on a single phone or independently.
- **Pre-Score Veto Gates Section**:
  - 5 interactive veto cards with instant disqualification banner if any gate is tripped.
- **5-Slider 100-Point Rubric**:
  - Tactile range sliders with colored numeric indicators:
    1. 🚊 Transit & Commute Friction (0 - 25 pts)
    2. 📐 Usable Layout & Storage Ergonomics (0 - 25 pts)
    3. 🔇 In-Unit Environmental Quality & Noise Control (0 - 20 pts)
    4. 💵 Total Financial Reality & Net Value (0 - 15 pts)
    5. 🏢 Building Operations & Everyday Amenities (0 - 15 pts)
  - Expandable detailed rubric guides under each slider providing prompt criteria and quick point suggestions.
  - Freeform tour notes textarea (e.g., sound isolation test, cat litter placement check).
- **Dual-Reviewer Consensus Panel**:
  - Live preview of Composite Score, Divergence Delta, and consensus tier.
  - Category comparison breakdown highlighting where Zach and Ima diverge when $\Delta > 8$ pts.
- **Save & Sync Bar**:
  - One-tap "Save Evaluation" with instant Firestore write and local offline backup.

---

## Verification Plan

### Automated Build & Type Verification
- Execute `npm run build` to verify Next.js App Router compilation, static page generation for `/tour/[unitId]`, and zero TypeScript diagnostic errors.
- Run `npm run lint` to guarantee ESLint rules pass.

### Manual Verification
1. **Pre-Score Veto Gate Testing**:
   - Navigate to `/tour/360-huguenot_4B`.
   - Trip the "Severe Rail / Street Acoustic Leakage" veto gate.
   - Verify unit status immediately switches to "Disqualified / Tier 4: Cut / Pass" and sliders are marked bypassed.
2. **100-Point Scoring & Sliders Testing**:
   - Untrip the veto gate and enter scores across all 5 sliders.
   - Verify total score updates dynamically and caps at exactly 100.
3. **Dual-Reviewer Consensus Matrix Testing**:
   - Switch to Reviewer 2 (Ima) and enter complementary scores.
   - Verify Composite Score, Divergence Delta ($\Delta$), and correct Tier assignment (Top Contender $\ge 85$, $\Delta \le 8$; Solid Backup $75-84$, $\Delta \le 8$; Split Decision $\ge 75$, $\Delta > 8$).
4. **Sorting Verification on Listing Board**:
   - Return to `/` and select "Scorecard: Highest Composite".
   - Confirm evaluated units sort to the top in correct descending composite score order.
   - Select "Scorecard: Lowest Divergence (Δ)".
   - Confirm units sort by lowest divergence delta ascending.
5. **Offline & Mobile UX Verification**:
   - Test responsive layout at 375px mobile viewport width.
   - Verify offline persistence survives simulated page refresh without Firestore errors.
