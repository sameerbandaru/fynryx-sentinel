"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

export default function CheckoutPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  return (
    <main>
      <h1>Checkout</h1>
      <label>
        Guest name
        <input
          aria-label="Guest name"
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </label>
      <p id="total">120.00</p>
      <button onClick={() => router.push("/confirmation")}>Continue</button>
    </main>
  );
}
