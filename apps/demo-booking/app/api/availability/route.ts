import { NextResponse } from "next/server";

const MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "defective" ? "defective" : "clean";

export async function GET() {
  if (MODE === "defective") {
    // N-02: the availability request fails with 500 in defective mode.
    return NextResponse.json({ error: "availability backend failure" }, { status: 500 });
  }
  return NextResponse.json({ rooms: 3 }, { status: 200 });
}
