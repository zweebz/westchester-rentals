"use client";

import { useEffect, useId, useRef, useState } from "react";
import { addDoc, collection } from "firebase/firestore";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  Mail,
  MessageSquareHeart,
  Send,
  X,
} from "lucide-react";
import { db } from "@/lib/firebase";

const RECIPIENT_EMAIL = "zachary.zweibel@gmail.com";
const SENDER_EMAIL = "iottoduring@gmail.com";

const FEEDBACK_CATEGORIES = [
  "Feature Idea",
  "Bug / Glitch",
  "Building / Filter Request",
  "General",
] as const;

type FeedbackCategory = (typeof FEEDBACK_CATEGORIES)[number];

function buildEmailLinks(category: FeedbackCategory, message: string, pageUrl: string) {
  const subject = `[Westchester Rentals] Ima's Feedback: ${category}`;
  const body = [
    `From: Ima (${SENDER_EMAIL})`,
    `Category: ${category}`,
    pageUrl ? `Page: ${pageUrl}` : "",
    "",
    message.trim(),
  ]
    .filter((line, idx, arr) => line !== "" || (idx > 0 && arr[idx - 1] !== ""))
    .join("\n");

  const mailtoUrl = `mailto:${RECIPIENT_EMAIL}?subject=${encodeURIComponent(
    subject
  )}&body=${encodeURIComponent(body)}`;

  const gmailUrl = `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(
    RECIPIENT_EMAIL
  )}&su=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;

  return { mailtoUrl, gmailUrl };
}

export function ImasFeedbackModal() {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const titleId = useId();
  const hintId = useId();
  const errorId = useId();

  const [category, setCategory] = useState<FeedbackCategory>("Feature Idea");
  const [message, setMessage] = useState("");
  const [isMessageInvalid, setIsMessageInvalid] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [savedToCloud, setSavedToCloud] = useState<boolean | null>(null);
  const [submittedPayload, setSubmittedPayload] = useState<{
    category: FeedbackCategory;
    message: string;
    pageUrl: string;
  } | null>(null);

  // Safari fallback for declarative light-dismiss (`closedby="any"`)
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if ("closedBy" in HTMLDialogElement.prototype) return;

    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return (
        e.clientX < r.left ||
        e.clientX > r.right ||
        e.clientY < r.top ||
        e.clientY > r.bottom
      );
    };

    let pressedOutside = false;
    const onPointerDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onPointerUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) {
        dialog.close();
      }
      pressedOutside = false;
    };

    dialog.addEventListener("pointerdown", onPointerDown);
    dialog.addEventListener("pointerup", onPointerUp);
    return () => {
      dialog.removeEventListener("pointerdown", onPointerDown);
      dialog.removeEventListener("pointerup", onPointerUp);
    };
  }, []);

  const openModal = () => {
    setSubmittedPayload(null);
    setSavedToCloud(null);
    setIsMessageInvalid(false);
    dialogRef.current?.showModal();
  };

  const closeModal = () => {
    if (dialogRef.current) {
      dialogRef.current.returnValue = "";
      dialogRef.current.close();
    }
  };

  const syncInvalidState = () => {
    const el = textareaRef.current;
    if (!el) return;
    setIsMessageInvalid(!el.validity.valid);
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const el = textareaRef.current;
    const trimmed = message.trim();
    if (!el || trimmed.length < 5) {
      setIsMessageInvalid(true);
      el?.focus();
      return;
    }

    setSubmitting(true);
    const pageUrl =
      typeof window !== "undefined" ? window.location.href.slice(0, 500) : "";

    let cloudOk = false;
    if (db) {
      try {
        await addDoc(collection(db, "feedback"), {
          sender_name: "Ima",
          sender_email: SENDER_EMAIL,
          recipient_email: RECIPIENT_EMAIL,
          category,
          message: trimmed,
          page_url: pageUrl,
          created_at: new Date().toISOString(),
          emailed_at: null,
        });
        cloudOk = true;
      } catch (err) {
        console.warn("Could not save feedback to Firestore:", err);
      }
    }

    setSavedToCloud(cloudOk);
    setSubmittedPayload({ category, message: trimmed, pageUrl });
    setMessage("");
    setIsMessageInvalid(false);
    setSubmitting(false);
  };

  const links = submittedPayload
    ? buildEmailLinks(
        submittedPayload.category,
        submittedPayload.message,
        submittedPayload.pageUrl
      )
    : null;

  return (
    <>
      <button
        type="button"
        onClick={openModal}
        className="inline-flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-500/15 px-3.5 py-2 text-xs font-semibold text-rose-200 shadow-sm transition hover:border-rose-400/70 hover:bg-rose-500/25 hover:text-white cursor-pointer"
      >
        <MessageSquareHeart className="h-4 w-4 text-rose-400" />
        Ima&apos;s Feedback
      </button>

      <dialog
        ref={dialogRef}
        aria-labelledby={titleId}
        {...({ closedby: "any" } as Record<string, string>)}
        onClose={() => {
          if (dialogRef.current) {
            dialogRef.current.returnValue = "";
          }
        }}
        className="m-auto max-h-[90dvh] w-[min(94vw,32rem)] overflow-y-auto rounded-2xl border border-slate-700/80 bg-slate-900 p-0 text-slate-100 shadow-2xl"
      >
        <div className="p-6">
          <div className="flex items-start justify-between gap-4 border-b border-slate-800 pb-4">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-rose-500/30 bg-rose-500/15">
                <MessageSquareHeart className="h-5 w-5 text-rose-400" />
              </div>
              <div>
                <h1 id={titleId} className="text-lg font-semibold text-white">
                  Ima&apos;s Feedback
                </h1>
                <p className="text-xs text-slate-400">
                  Send Zach ideas to improve the apartment tracker
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={closeModal}
              aria-label="Close feedback dialog"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {submittedPayload && links ? (
            <div className="mt-5 space-y-4">
              <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
                <div className="flex items-start gap-2.5">
                  <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
                  <div className="text-sm">
                    <p className="font-semibold text-emerald-200">
                      {savedToCloud
                        ? "Feedback saved for Zach!"
                        : "Ready to email Zach!"}
                    </p>
                    <p className="mt-1 text-xs text-emerald-300/80">
                      {savedToCloud
                        ? `Saved to Firestore and queued to email ${RECIPIENT_EMAIL} automatically. You can also send it right now with one tap below:`
                        : `Tap a button below to send your feedback straight to ${RECIPIENT_EMAIL}:`}
                    </p>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                <a
                  href={links.gmailUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-sky-500 px-4 py-2.5 text-xs font-semibold text-white shadow-md shadow-sky-500/20 transition hover:bg-sky-400"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  Send Now via Gmail
                </a>
                <a
                  href={links.mailtoUrl}
                  className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-700 bg-slate-800 px-4 py-2.5 text-xs font-semibold text-slate-200 transition hover:border-slate-600 hover:bg-slate-700 hover:text-white"
                >
                  <Mail className="h-3.5 w-3.5" />
                  Open Mail App
                </a>
              </div>

              <div className="flex items-center justify-between pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setSubmittedPayload(null);
                    setSavedToCloud(null);
                  }}
                  className="text-xs font-medium text-sky-400 hover:text-sky-300 cursor-pointer"
                >
                  Send another note
                </button>
                <button
                  type="button"
                  onClick={closeModal}
                  className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-700 hover:text-white cursor-pointer"
                >
                  Done
                </button>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2.5 text-xs text-slate-400">
                <span>
                  From: <strong className="text-slate-200">Ima</strong> (
                  {SENDER_EMAIL})
                </span>
                <span>
                  To: <strong className="text-slate-200">Zach</strong> (
                  {RECIPIENT_EMAIL})
                </span>
              </div>

              <div>
                <span className="mb-2 block text-xs font-medium text-slate-300">
                  Category
                </span>
                <div className="flex flex-wrap gap-2">
                  {FEEDBACK_CATEGORIES.map((cat) => {
                    const active = category === cat;
                    return (
                      <button
                        key={cat}
                        type="button"
                        onClick={() => setCategory(cat)}
                        className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition cursor-pointer ${
                          active
                            ? "border-rose-500/60 bg-rose-500/20 text-rose-200"
                            : "border-slate-800 bg-slate-950/70 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                        }`}
                      >
                        {cat}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <label
                  htmlFor="imas-feedback-message"
                  className="mb-1 block text-xs font-medium text-slate-300"
                >
                  What should Zach add, fix, or improve?
                </label>
                <span id={hintId} className="mb-2 block text-[11px] text-slate-500">
                  At least 5 characters (up to 2,000).
                </span>
                <textarea
                  ref={textareaRef}
                  id="imas-feedback-message"
                  name="message"
                  rows={5}
                  required
                  minLength={5}
                  maxLength={2000}
                  autoFocus
                  value={message}
                  onChange={(e) => {
                    setMessage(e.target.value);
                    if (isMessageInvalid) syncInvalidState();
                  }}
                  onBlur={syncInvalidState}
                  aria-invalid={isMessageInvalid ? "true" : "false"}
                  aria-describedby={
                    isMessageInvalid ? `${hintId} ${errorId}` : hintId
                  }
                  placeholder="e.g., Can we add a filter for in-unit laundry or track another building in White Plains?"
                  className="feedback-textarea w-full rounded-xl border border-slate-700 bg-slate-950/90 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                />
                <div
                  id={errorId}
                  className="feedback-error-msg mt-1.5 items-center gap-1.5 text-xs text-rose-400"
                >
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>Please enter at least 5 characters of feedback.</span>
                </div>
              </div>

              <div className="flex items-center justify-end gap-2.5 pt-2">
                <button
                  type="button"
                  onClick={closeModal}
                  className="rounded-xl border border-slate-700 bg-slate-800/80 px-4 py-2 text-xs font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-2 rounded-xl bg-rose-500 px-4 py-2 text-xs font-semibold text-white shadow-md shadow-rose-500/20 transition hover:bg-rose-400 disabled:opacity-50 cursor-pointer"
                >
                  <Send className="h-3.5 w-3.5" />
                  {submitting ? "Sending..." : "Send Feedback"}
                </button>
              </div>
            </form>
          )}
        </div>
      </dialog>
    </>
  );
}
