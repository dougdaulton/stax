import withSerwistInit from "@serwist/next";
import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withSerwist = withSerwistInit({
  swSrc: "app/sw.ts",
  swDest: "public/sw.js",
  disable: process.env.NODE_ENV === "development",
});

// Translations: next-intl reads the locale and messages from i18n/request.ts
// (docs/TRANSLATIONS.md).
const withNextIntl = createNextIntlPlugin("./i18n/request.ts");

// Where the Python backend listens, as seen from the Next.js server.
const API_INTERNAL_URL = (process.env.API_INTERNAL_URL ?? "http://localhost:8000").replace(
  /\/+$/,
  ""
);

const nextConfig: NextConfig = {
  output: "standalone",
  experimental: {
    serverActions: { bodySizeLimit: "4mb" },
  },
  // The browser talks to one origin; /api/* goes to the Python backend, so its
  // httpOnly session cookie and the Google OAuth callback stay same-site.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_INTERNAL_URL}/api/:path*` }];
  },
};

export default withSerwist(withNextIntl(nextConfig));
