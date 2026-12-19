import type { Metadata } from "next";
import Link from "next/link";

import { SessionNav, SessionProvider } from "../components/session";
import "./globals.css";

export const metadata: Metadata = {
  title: "Fynryx Sentinel",
  description: "Autonomous application testing with independent verification.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <SessionProvider>
          <div className="shell">
            <nav className="rail" aria-label="Primary">
              <p className="mono">Fynryx Sentinel</p>
              <ul>
                <li>
                  <Link href="/runs">Runs</Link>
                </li>
                <li>
                  <Link href="/targets">Targets</Link>
                </li>
                <li>
                  <Link href="/settings">Settings</Link>
                </li>
              </ul>
              <SessionNav />
            </nav>
            <main className="content">{children}</main>
          </div>
        </SessionProvider>
      </body>
    </html>
  );
}
