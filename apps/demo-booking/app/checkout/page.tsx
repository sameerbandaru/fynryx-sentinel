"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { applyDefect, defectActive } from "../../lib/apply-defects";
import { FARE } from "../../lib/seed";

export default function CheckoutPage() {
  const router = useRouter();
  const nameRef = useRef<HTMLInputElement>(null);
  const checkInRef = useRef<HTMLInputElement>(null);
  const checkOutRef = useRef<HTMLInputElement>(null);
  const [seats, setSeats] = useState(1);
  const [promo, setPromo] = useState("");
  const [promoApplied, setPromoApplied] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [availability, setAvailability] = useState("checking…");

  useEffect(() => {
    // N-02: the availability request fails in defective mode.
    fetch("/api/availability")
      .then((response) => {
        if (!response.ok) throw new Error("unavailable");
        return response.json();
      })
      .then((data) => setAvailability(`${data.rooms} rooms available`))
      .catch(() => setAvailability("availability unknown"));
  }, []);

  // F-01: the total is not recomputed after the seat count changes.
  const base = applyDefect("F-01", FARE * seats, FARE);
  // F-03: the promo code does not reduce the total.
  const total = applyDefect("F-03", promoApplied ? base * 0.9 : base, base);

  function submit() {
    setError(null);
    const name = nameRef.current?.value ?? "";
    const checkIn = checkInRef.current?.value ?? "";
    const checkOut = checkOutRef.current?.value ?? "";
    // V-01: an empty guest name submits in defective mode.
    if (applyDefect("V-01", name.trim().length === 0, false)) {
      setError("Please enter a guest name.");
      return;
    }
    // V-02: an invalid date range submits in defective mode.
    if (applyDefect("V-02", checkOut <= checkIn, false)) {
      setError("Check-out must be after check-in.");
      return;
    }
    setPending(true);
    window.setTimeout(() => {
      setPending(false);
      const suffix = name ? `?name=${encodeURIComponent(name)}` : "";
      router.push(`/confirmation${suffix}`);
    }, 500);
  }

  return (
    <main>
      <h1>Checkout</h1>
      <p data-testid="availability">{availability}</p>
      <label>
        Seats
        <select
          aria-label="Seats"
          value={seats}
          onChange={(event) => setSeats(Number(event.target.value))}
        >
          <option value={1}>1</option>
          <option value={2}>2</option>
          <option value={3}>3</option>
          <option value={4}>4</option>
        </select>
      </label>
      <label>
        Guest name
        <input ref={nameRef} aria-label="Guest name" />
      </label>
      <label>
        Check-in
        <input ref={checkInRef} aria-label="Check-in" type="date" defaultValue="2026-12-18" />
      </label>
      <label>
        Check-out
        <input ref={checkOutRef} aria-label="Check-out" type="date" defaultValue="2026-12-20" />
      </label>
      <label>
        Promo code
        <input
          aria-label="Promo code"
          value={promo}
          onChange={(event) => setPromo(event.target.value)}
        />
      </label>
      <button onClick={() => setPromoApplied(true)}>Apply promo</button>
      <p id="total" data-testid="total">
        {total.toFixed(2)}
      </p>
      {error ? <p role="alert">{error}</p> : null}
      <button onClick={submit} disabled={pending && !defectActive("V-04")}>
        Continue
      </button>
    </main>
  );
}
