"use client";

import { useEffect, useState } from "react";

import { applyDefect } from "../../lib/apply-defects";

const RESULTS = [
  { name: "Harbour View", price: 120 },
  { name: "Garden Suite", price: 45 },
  { name: "Attic Room", price: 9 },
];

const NIGHTS = ["2026-12-18", "2026-12-19", "2026-12-20", "2026-12-21"];

function dateFromUrl(): string {
  return new URLSearchParams(window.location.search).get("date") ?? "";
}

export default function ResultsPage() {
  const [query, setQuery] = useState({ date: "", end: "", sort: "", empty: "" });

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setQuery({
      date: params.get("date") ?? "",
      end: params.get("end") ?? "",
      sort: params.get("sort") ?? "",
      empty: params.get("empty") ?? "",
    });
  }, []);

  // F-02: the end date of the range is excluded in defective mode.
  const rangeEnd = query.end || query.date;
  const nights = NIGHTS.filter((night) => {
    if (!query.date) return true;
    return applyDefect("F-02", night <= rangeEnd, night < rangeEnd);
  });

  // F-06: lexicographic price sort in defective mode.
  const sorted = [...RESULTS].sort((a, b) =>
    applyDefect("F-06", a.price - b.price, String(a.price).localeCompare(String(b.price)))
  );

  return (
    <main>
      <h1>Results</h1>
      <img
        src={applyDefect("N-01", "/room.png", "/definitely-missing.png")}
        alt="Room"
        width={16}
        height={16}
      />
      {query.empty ? (
        applyDefect("V-03", <p>No stays match your filters.</p>, <span />)
      ) : (
        <ul data-testid="rooms">
          {sorted.map((result) => (
            <li key={result.name}>
              {result.name} — {result.price}.00 per night
            </li>
          ))}
        </ul>
      )}
      <ul data-testid="nights">
        {nights.map((night) => (
          <li key={night}>{night}</li>
        ))}
      </ul>
      <button
        onClick={() => {
          const date = dateFromUrl();
          const suffix = date ? `?date=${encodeURIComponent(date)}` : "";
          window.location.href = `/checkout${suffix}`;
        }}
      >
        Book
      </button>
      <button
        onClick={() => {
          const date = dateFromUrl();
          const suffix = applyDefect(
            "F-05",
            date ? `?date=${encodeURIComponent(date)}` : "",
            ""
          );
          window.location.href = `/search${suffix}`;
        }}
      >
        Back to search
      </button>
    </main>
  );
}
