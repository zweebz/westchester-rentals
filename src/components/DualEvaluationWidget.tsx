"use client";

import { useState } from "react";
import {
  Check,
  HeartHandshake,
  MessageSquareText,
  Star,
  UserCheck,
} from "lucide-react";
import type {
  EvaluationStatus,
  ReviewerEvaluation,
  ReviewerKey,
  Unit,
} from "@/types/database";

const STATUS_OPTIONS: EvaluationStatus[] = [
  "Shortlist",
  "Tour Requested",
  "Toured",
  "Applied",
  "Rejected",
];

const STATUS_STYLES: Record<EvaluationStatus, string> = {
  Shortlist: "border-emerald-500/50 bg-emerald-500/20 text-emerald-200",
  "Tour Requested": "border-sky-500/50 bg-sky-500/20 text-sky-200",
  Toured: "border-indigo-500/50 bg-indigo-500/20 text-indigo-200",
  Applied: "border-amber-500/50 bg-amber-500/20 text-amber-200",
  Rejected: "border-rose-500/50 bg-rose-500/20 text-rose-200",
};

interface DualEvaluationWidgetProps {
  unit: Unit;
  onSaveEvaluation: (
    unitId: string,
    reviewer: ReviewerKey,
    evaluation: ReviewerEvaluation
  ) => Promise<void> | void;
}

export function DualEvaluationWidget({
  unit,
  onSaveEvaluation,
}: DualEvaluationWidgetProps) {
  const [activeTab, setActiveTab] = useState<"split" | ReviewerKey>("split");
  const [savingReviewer, setSavingReviewer] = useState<ReviewerKey | null>(
    null
  );

  const zachEval: ReviewerEvaluation = unit.evaluations?.zach ?? {
    rating: 0,
    status: "Shortlist",
    notes: "",
    updated_at: "",
  };

  const imaEval: ReviewerEvaluation = unit.evaluations?.ima ?? {
    rating: 0,
    status: "Shortlist",
    notes: "",
    updated_at: "",
  };

  const [zachNotesDraft, setZachNotesDraft] = useState(zachEval.notes);
  const [imaNotesDraft, setImaNotesDraft] = useState(imaEval.notes);

  const isMutualShortlist =
    Boolean(unit.evaluations?.zach && unit.evaluations?.ima) &&
    unit.evaluations?.zach?.status === "Shortlist" &&
    unit.evaluations?.ima?.status === "Shortlist";

  const triggerUpdate = async (
    reviewer: ReviewerKey,
    partial: Partial<ReviewerEvaluation>
  ) => {
    const base = reviewer === "zach" ? zachEval : imaEval;
    const currentDraft = reviewer === "zach" ? zachNotesDraft : imaNotesDraft;
    const nextEval: ReviewerEvaluation = {
      rating: partial.rating ?? (base.rating || 4),
      status: partial.status ?? base.status ?? "Shortlist",
      notes: partial.notes !== undefined ? partial.notes : currentDraft,
      updated_at: new Date().toISOString(),
    };
    setSavingReviewer(reviewer);
    try {
      await onSaveEvaluation(unit.id, reviewer, nextEval);
    } finally {
      setSavingReviewer(null);
    }
  };

  const renderReviewerCard = (
    reviewer: ReviewerKey,
    label: "Zach" | "Ima",
    evaluation: ReviewerEvaluation,
    hasSavedRecord: boolean,
    notesDraft: string,
    setNotesDraft: (val: string) => void
  ) => {
    const accentColor =
      reviewer === "zach"
        ? "border-sky-500/30 bg-sky-950/15"
        : "border-purple-500/30 bg-purple-950/15";

    return (
      <div
        key={reviewer}
        className={`flex flex-col justify-between rounded-xl border p-4 ${accentColor}`}
      >
        <div>
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-white">
                <UserCheck className="h-4 w-4 text-sky-400" />
                {label}&apos;s Review
              </span>
              {hasSavedRecord && (
                <span
                  className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                    STATUS_STYLES[evaluation.status]
                  }`}
                >
                  {evaluation.status}
                </span>
              )}
            </div>

            {/* 1-5 Star Rating */}
            <div className="flex items-center gap-0.5">
              {[1, 2, 3, 4, 5].map((starValue) => {
                const filled = starValue <= evaluation.rating;
                return (
                  <button
                    key={starValue}
                    type="button"
                    aria-label={`Rate ${starValue} stars for ${label}`}
                    onClick={() =>
                      triggerUpdate(reviewer, { rating: starValue })
                    }
                    className="p-0.5 transition hover:scale-110"
                  >
                    <Star
                      className={`h-4 w-4 ${
                        filled
                          ? "fill-amber-400 text-amber-400"
                          : "text-slate-600 hover:text-amber-300"
                      }`}
                    />
                  </button>
                );
              })}
            </div>
          </div>

          {/* Status Selector Pills */}
          <div className="mt-3 flex flex-wrap gap-1.5">
            {STATUS_OPTIONS.map((statusOption) => {
              const selected =
                hasSavedRecord && evaluation.status === statusOption;
              return (
                <button
                  key={statusOption}
                  type="button"
                  onClick={() =>
                    triggerUpdate(reviewer, { status: statusOption })
                  }
                  className={`rounded-md border px-2 py-1 text-[11px] font-medium transition ${
                    selected
                      ? STATUS_STYLES[statusOption]
                      : "border-slate-800 bg-slate-900/80 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                  }`}
                >
                  {statusOption}
                </button>
              );
            })}
          </div>

          {/* Quick Notes Input */}
          <div className="mt-3">
            <label className="mb-1 flex items-center gap-1 text-[11px] text-slate-400">
              <MessageSquareText className="h-3 w-3" />
              Notes
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={notesDraft}
                onChange={(e) => setNotesDraft(e.target.value)}
                placeholder={`Add ${label}'s notes on layout, light, commute...`}
                className="w-full rounded-lg border border-slate-800 bg-slate-950/90 px-2.5 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
              />
              <button
                type="button"
                onClick={() => triggerUpdate(reviewer, { notes: notesDraft })}
                disabled={savingReviewer === reviewer}
                className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:border-sky-500/50 hover:bg-slate-700 disabled:opacity-50"
              >
                <Check className="h-3.5 w-3.5 text-emerald-400" />
                Save
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="mt-4 border-t border-slate-800/80 pt-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Dual Evaluation
          </span>
          {isMutualShortlist && (
            <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/40 bg-rose-500/15 px-2.5 py-0.5 text-xs font-semibold text-rose-200">
              <HeartHandshake className="h-3.5 w-3.5 text-rose-400" />
              Mutual Shortlist
            </span>
          )}
        </div>

        {/* Reviewer View Mode Toggle */}
        <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setActiveTab("split")}
            className={`rounded-md px-2.5 py-1 font-medium transition ${
              activeTab === "split"
                ? "bg-slate-800 text-white"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Both
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("zach")}
            className={`rounded-md px-2.5 py-1 font-medium transition ${
              activeTab === "zach"
                ? "bg-sky-500/20 text-sky-200"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Zach
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("ima")}
            className={`rounded-md px-2.5 py-1 font-medium transition ${
              activeTab === "ima"
                ? "bg-purple-500/20 text-purple-200"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Ima
          </button>
        </div>
      </div>

      <div
        className={`grid gap-3 ${
          activeTab === "split" ? "md:grid-cols-2" : "grid-cols-1"
        }`}
      >
        {(activeTab === "split" || activeTab === "zach") &&
          renderReviewerCard(
            "zach",
            "Zach",
            zachEval,
            Boolean(unit.evaluations?.zach),
            zachNotesDraft,
            setZachNotesDraft
          )}
        {(activeTab === "split" || activeTab === "ima") &&
          renderReviewerCard(
            "ima",
            "Ima",
            imaEval,
            Boolean(unit.evaluations?.ima),
            imaNotesDraft,
            setImaNotesDraft
          )}
      </div>
    </div>
  );
}

