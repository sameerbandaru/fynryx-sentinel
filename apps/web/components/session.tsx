"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";

import { ApiError, logout, verifySession } from "../lib/api/client";

type SessionState = {
  status: "loading" | "authenticated" | "anonymous";
  userId: string | null;
  signOut: () => Promise<void>;
};

const SessionContext = createContext<SessionState>({
  status: "loading",
  userId: null,
  signOut: async () => {},
});

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [status, setStatus] = useState<SessionState["status"]>("loading");
  const [userId, setUserId] = useState<string | null>(null);

  useEffect(() => {
    if (pathname === "/login") {
      setStatus("anonymous");
      setUserId(null);
      return;
    }
    let active = true;
    verifySession()
      .then((session) => {
        if (!active) return;
        setUserId(session.user_id);
        setStatus("authenticated");
      })
      .catch((err: unknown) => {
        if (!active) return;
        setUserId(null);
        setStatus("anonymous");
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
        }
      });
    return () => {
      active = false;
    };
  }, [pathname, router]);

  async function signOut() {
    try {
      await logout();
    } catch {
      // Session may already be expired; clearing local state is still correct.
    }
    setUserId(null);
    setStatus("anonymous");
    router.replace("/login");
  }

  return (
    <SessionContext.Provider value={{ status, userId, signOut }}>
      {children}
    </SessionContext.Provider>
  );
}

export function SessionNav() {
  const { status, signOut } = useContext(SessionContext);
  if (status === "authenticated") {
    return (
      <button type="button" onClick={signOut}>
        Sign out
      </button>
    );
  }
  if (status === "anonymous") {
    return <Link href="/login">Sign in</Link>;
  }
  return null;
}
