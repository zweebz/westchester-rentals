"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import {
  GoogleAuthProvider,
  getRedirectResult,
  onAuthStateChanged,
  signInWithPopup,
  signInWithRedirect,
  signOut as firebaseSignOut,
  type User,
} from "firebase/auth";
import { AlertTriangle, Building2, Lock, LogIn } from "lucide-react";
import { auth, isFirebaseConfigured } from "@/lib/firebase";
import type { ReviewerDisplayName, ReviewerKey } from "@/types/database";

const ALLOWED_USERS: Record<
  string,
  { reviewerKey: ReviewerKey; displayName: ReviewerDisplayName }
> = {
  "zachary.zweibel@gmail.com": { reviewerKey: "zach", displayName: "Zach" },
  "iottoduring@gmail.com": { reviewerKey: "ima", displayName: "Ima" },
};

interface AuthContextValue {
  user: User | null;
  reviewerKey: ReviewerKey;
  displayName: ReviewerDisplayName;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  reviewerKey: "zach",
  displayName: "Zach",
  signOut: async () => {},
});

export function useAuth(): AuthContextValue {
  return useContext(AuthContext);
}

function getAllowedProfile(user: User | null) {
  if (!user?.email) return null;
  return ALLOWED_USERS[user.email.trim().toLowerCase()] ?? null;
}

export function AuthGate({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState<boolean>(isFirebaseConfigured);
  const [signingIn, setSigningIn] = useState<boolean>(false);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    if (!auth) {
      setChecking(false);
      return;
    }

    // Complete any pending mobile redirect sign-in
    getRedirectResult(auth).catch((err) => {
      const code = (err as { code?: string })?.code;
      if (code && code !== "auth/popup-closed-by-user") {
        setAuthError(
          `Sign-in failed (${code}). Please try signing in with Google again.`
        );
      }
    });

    const unsubscribe = onAuthStateChanged(auth, async (nextUser) => {
      if (!nextUser) {
        setUser(null);
        setChecking(false);
        return;
      }

      const profile = getAllowedProfile(nextUser);
      if (!profile || !nextUser.emailVerified) {
        const rejectedEmail = nextUser.email || "this account";
        setAuthError(
          `Access restricted: ${rejectedEmail} is not authorized. Please sign in with Zach's or Ima's Google account.`
        );
        setUser(null);
        setChecking(false);
        try {
          if (auth) await firebaseSignOut(auth);
        } catch {
          // Ignore sign-out cleanup error
        }
        return;
      }

      setAuthError(null);
      setUser(nextUser);
      setChecking(false);
    });

    return () => unsubscribe();
  }, []);

  const handleGoogleSignIn = useCallback(async () => {
    if (!auth) return;
    setSigningIn(true);
    setAuthError(null);

    const provider = new GoogleAuthProvider();
    provider.setCustomParameters({ prompt: "select_account" });

    try {
      await signInWithPopup(auth, provider);
    } catch (err) {
      const code = (err as { code?: string })?.code || "";
      if (
        code === "auth/popup-blocked" ||
        code === "auth/operation-not-supported-in-this-environment"
      ) {
        try {
          await signInWithRedirect(auth, provider);
          return;
        } catch (redirectErr) {
          const rCode = (redirectErr as { code?: string })?.code || "unknown";
          setAuthError(`Sign-in redirect failed (${rCode}). Please try again.`);
        }
      } else if (code !== "auth/popup-closed-by-user" && code !== "auth/cancelled-popup-request") {
        setAuthError(
          `Google sign-in failed (${code || "unknown error"}). Please try again.`
        );
      }
    } finally {
      setSigningIn(false);
    }
  }, []);

  const handleSignOut = useCallback(async () => {
    if (!auth) return;
    await firebaseSignOut(auth);
    setUser(null);
  }, []);

  // Offline / unconfigured local dev fallback
  if (!isFirebaseConfigured || !auth) {
    return (
      <AuthContext.Provider
        value={{
          user: null,
          reviewerKey: "zach",
          displayName: "Zach",
          signOut: handleSignOut,
        }}
      >
        {children}
      </AuthContext.Provider>
    );
  }

  if (checking) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 px-6">
        <div className="flex flex-col items-center gap-3 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-slate-800 bg-slate-900 shadow-lg">
            <Building2 className="h-6 w-6 animate-pulse text-sky-400" />
          </div>
          <p className="text-sm font-medium text-slate-300">
            Checking Google sign-in...
          </p>
        </div>
      </main>
    );
  }

  const profile = getAllowedProfile(user);

  if (!user || !profile) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 px-6 py-12">
        <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/85 p-8 shadow-2xl backdrop-blur">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-sky-500/30 bg-sky-500/15">
              <Lock className="h-5 w-5 text-sky-400" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-white">
                Westchester 2BR Tracker
              </h1>
              <p className="text-xs text-slate-400">
                Private dashboard for Zach &amp; Ima
              </p>
            </div>
          </div>

          <p className="mt-5 text-sm leading-relaxed text-slate-300">
            Sign in with your authorized Google account to view live 2-bedroom
            inventory, pricing history, and tour scorecards.
          </p>

          {authError && (
            <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-xs text-rose-200">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <span>{authError}</span>
            </div>
          )}

          <button
            type="button"
            onClick={handleGoogleSignIn}
            disabled={signingIn}
            className="mt-6 flex w-full items-center justify-center gap-2.5 rounded-xl bg-white px-4 py-3 text-sm font-semibold text-slate-900 shadow-md transition hover:bg-slate-100 disabled:opacity-60 cursor-pointer"
          >
            <LogIn className="h-4 w-4 text-slate-700" />
            {signingIn ? "Signing in..." : "Sign in with Google"}
          </button>

          <p className="mt-4 text-center text-[11px] text-slate-500">
            Access is restricted via Firebase Authentication &amp; Firestore
            Security Rules.
          </p>
        </div>
      </main>
    );
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        reviewerKey: profile.reviewerKey,
        displayName: profile.displayName,
        signOut: handleSignOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
