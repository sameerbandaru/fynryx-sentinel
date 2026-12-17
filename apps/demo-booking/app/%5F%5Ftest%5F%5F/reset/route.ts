import { NextResponse } from "next/server";

export async function POST(request: Request) {
  const token = request.headers.get("x-verifier-token");
  if (!process.env.VERIFIER_TOKEN || token !== process.env.VERIFIER_TOKEN) {
    return NextResponse.json({ error: "forbidden" }, { status: 403 });
  }
  let seed = 1;
  try {
    const body = (await request.json()) as { seed?: unknown };
    if (typeof body?.seed === "number") seed = body.seed;
  } catch {
    // No body or non-JSON body: keep the default seed.
  }
  return NextResponse.json({ ok: true, seed });
}
