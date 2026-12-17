import { NextResponse } from "next/server";

const MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "defective" ? "defective" : "clean";

export async function GET(request: Request) {
  const fail = new URL(request.url).searchParams.get("fail") === "1";
  if (fail) {
    return NextResponse.json(
      { error: 'Traceback (most recent call last): Exception("unhandled profile failure")' },
      { status: 500 }
    );
  }
  if (MODE === "defective") {
    // N-04: the profile refresh fails with 401 in defective mode.
    return NextResponse.json(
      { error: 'Traceback (most recent call last): UnauthorizedError("session invalid")' },
      { status: 401 }
    );
  }
  return NextResponse.json({ name: "Ada Lovelace" }, { status: 200 });
}
