import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV === "development";
// Set MEDOPS_HTTPS=true when the site is served over HTTPS (adds HSTS + upgrade-insecure-requests).
const https = process.env.MEDOPS_HTTPS === "true";

/**
 * CSP without nonces (node_modules/next/dist/docs/01-app/02-guides/content-security-policy.md).
 * Trade-off: 'unsafe-inline' scripts are allowed because nonces force every page to render
 * dynamically (losing the prerendered shell). Still blocks third-party scripts, framing,
 * plugins, <base> hijacking and cross-site form posts. The browser never talks to the API
 * directly (BFF), so connect-src stays 'self'.
 */
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data:",
  "font-src 'self'",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
  ...(https ? ["upgrade-insecure-requests"] : []),
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: csp },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
  ...(https ? [{ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" }] : []),
];

const nextConfig: NextConfig = {
  // Static shell + streamed per-user data (see docs/ARCHITECTURE.md, frontend section).
  cacheComponents: true,
  partialPrefetching: true,
  // Self-contained server bundle for the Docker image (frontend/Dockerfile).
  output: "standalone",
  poweredByHeader: false,
  async headers() {
    return [{ source: "/(.*)", headers: securityHeaders }];
  },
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
