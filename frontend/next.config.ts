import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Static shell + streamed per-user data (see docs/ARCHITECTURE.md, frontend section).
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    // Pin the project root so a stray lockfile in a parent folder is never picked up.
    root: __dirname,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
