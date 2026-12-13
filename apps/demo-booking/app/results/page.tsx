"use client";

import { useRouter } from "next/navigation";

export default function ResultsPage() {
  const router = useRouter();
  return (
    <main>
      <h1>Results</h1>
      <p>Harbour View Room — 120.00 per night</p>
      <button onClick={() => router.push("/checkout")}>Book</button>
    </main>
  );
}
