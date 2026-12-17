"use client";

import { useEffect, useState } from "react";

import { applyDefect } from "../../lib/apply-defects";

export default function AccountPage() {
  const [profile, setProfile] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fail = new URLSearchParams(window.location.search).get("fail") === "1";
    fetch(`/api/profile${fail ? "?fail=1" : ""}`)
      .then(async (response) => {
        const body = await response.json();
        if (!response.ok) {
          // V-05: raw exception text is shown in defective mode.
          throw new Error(
            applyDefect(
              "V-05",
              "We couldn't load your profile. Please try again.",
              body.error
            )
          );
        }
        return body;
      })
      .then((body) => setProfile(body.name))
      .catch((exc: Error) => setError(exc.message));
  }, []);

  return (
    <main>
      <h1>Account</h1>
      {error ? <p role="alert" data-testid="profile-error">{error}</p> : null}
      {profile ? <p data-testid="profile">{profile}</p> : null}
    </main>
  );
}
