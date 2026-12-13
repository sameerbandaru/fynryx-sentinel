import { NextResponse } from "next/server";

export async function POST(request: Request) {
  const token = request.headers.get("x-verifier-token");
  if (!process.env.VERIFIER_TOKEN || token !== process.env.VERIFIER_TOKEN) {
    return NextResponse.json({ error: "forbidden" }, { status: 403 });
  }
  return NextResponse.json({ ok: true, seed: 1 });
}
