// Forwards /api/<path> to the FastAPI backend and streams the response back (JSON, PDFs, images and the
// agent's server-sent events). The backend address is read at run time from BACKEND_INTERNAL_URL.
import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

const BACKEND = (process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const PASS = ["content-type", "content-disposition", "cache-control"];

async function forward(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const url = `${BACKEND}/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;
  const init: RequestInit & { duplex?: string } = {
    method: req.method,
    headers: { "content-type": req.headers.get("content-type") || "application/json", accept: req.headers.get("accept") || "*/*" },
    cache: "no-store",
    signal: req.signal,
  };
  if (!["GET", "HEAD"].includes(req.method)) {
    init.body = await req.text();
  }
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch {
    return Response.json({ detail: "The backend service cannot be reached." }, { status: 502 });
  }
  const headers = new Headers();
  for (const h of PASS) {
    const v = res.headers.get(h);
    if (v) headers.set(h, v);
  }
  if ((res.headers.get("content-type") || "").includes("text/event-stream")) {
    headers.set("cache-control", "no-cache, no-transform");
    headers.set("x-accel-buffering", "no");
  }
  return new Response(res.body, { status: res.status, headers });
}

export { forward as GET, forward as POST, forward as PATCH, forward as PUT, forward as DELETE };
