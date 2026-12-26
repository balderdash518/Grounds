import path from "node:path";
import type { NextConfig } from "next";

// The browser only talks to this Next.js server. Calls to /api/* are forwarded to the FastAPI backend by
// app/api/[...path]/route.ts, which reads BACKEND_INTERNAL_URL at run time (so one image works anywhere).
const config: NextConfig = {
  output: "standalone",
  // this folder is the project root (a lockfile higher up the disk must not be taken as the root)
  outputFileTracingRoot: path.resolve(__dirname),
  turbopack: { root: path.resolve(__dirname) },
  poweredByHeader: false,
  reactStrictMode: true,
};

export default config;
