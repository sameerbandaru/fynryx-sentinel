"use client";

import { useRouter } from "next/navigation";

export default function SearchPage() {
  const router = useRouter();
  return (
    <main>
      <h1>Find a stay</h1>
      <button onClick={() => router.push("/results")}>Search</button>
    </main>
  );
}
