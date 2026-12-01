"use client";

import { Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { TourWalkthroughClient } from "./TourWalkthroughClient";

function TourPageContent() {
  const searchParams = useSearchParams();
  const unitId = searchParams.get("unitId")?.trim() || "";

  if (!unitId) {
    return (
      <main className="mx-auto flex min-h-screen max-w-xl flex-col items-center justify-center px-6 py-16 text-center">
        <h1 className="text-xl font-semibold text-white">
          No apartment unit selected
        </h1>
        <p className="mt-2 text-sm text-slate-400">
          Open a unit card from the dashboard to launch its tour walkthrough
          scorecard.
        </p>
        <Link
          href="/"
          className="mt-6 inline-flex items-center gap-2 rounded-lg border border-sky-500/40 bg-sky-500/15 px-4 py-2 text-sm font-medium text-sky-200 transition hover:bg-sky-500/25"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Dashboard
        </Link>
      </main>
    );
  }

  return <TourWalkthroughClient unitId={unitId} />;
}

export default function TourPage() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto flex min-h-screen max-w-xl items-center justify-center px-6 py-16 text-sm text-slate-400">
          Loading tour walkthrough...
        </main>
      }
    >
      <TourPageContent />
    </Suspense>
  );
}
