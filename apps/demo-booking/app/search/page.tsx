"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

export default function SearchPage() {
  const router = useRouter();
  const [date, setDate] = useState("");

  useEffect(() => {
    setDate(new URLSearchParams(window.location.search).get("date") ?? "");
  }, []);

  function search() {
    // Read the URL at click time so navigation is correct even before hydration.
    const fromUrl = new URLSearchParams(window.location.search).get("date") ?? "";
    const effective = date || fromUrl;
    const query = effective ? `?date=${encodeURIComponent(effective)}` : "";
    router.push(`/results${query}`);
  }

  return (
    <main>
      <h1>Find a stay</h1>
      <label>
        Check-in date
        <input
          aria-label="Check-in date"
          data-testid="date"
          value={date}
          onChange={(event) => setDate(event.target.value)}
        />
      </label>
      <button onClick={search}>Search</button>
    </main>
  );
}
