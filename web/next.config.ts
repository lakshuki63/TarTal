import type { NextConfig } from "next";

// The browser only talks to this server; /api is passed on to the TarTal backend, so the owner
// cookie is first-party and no CORS is needed. Rewrites are fixed at build time.
const apiUrl = process.env.TARTAL_API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: process.env.STANDALONE ? "standalone" : undefined, // for docker/web.Dockerfile
  agentRules: false,
  poweredByHeader: false,
  images: { unoptimized: true },
  rewrites: async () => [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }],
  // A capo search on a long song can take longer than the default 30 s on a slow server.
  experimental: { proxyTimeout: 180_000 },
  turbopack: {
    root: import.meta.dirname,
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } },
  },
};

export default nextConfig;
