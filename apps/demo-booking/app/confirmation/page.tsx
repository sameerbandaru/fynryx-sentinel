"use client";

import { useEffect, useState } from "react";

import { applyDefect, defectActive } from "../../lib/apply-defects";

export default function ConfirmationPage() {
  const [guest, setGuest] = useState("Guest");

  useEffect(() => {
    const name = new URLSearchParams(window.location.search).get("name");
    // F-04: the confirmation does not echo the guest name.
    setGuest(applyDefect("F-04", name || "Guest", "Guest"));
    if (defectActive("N-03")) {
      window.setTimeout(() => {
        throw new Error("Uncaught confirmation rendering failure");
      }, 100);
    }
  }, []);

  return (
    <main>
      <h1>Booking confirmed</h1>
      <p data-testid="guest">{guest}</p>
    </main>
  );
}
