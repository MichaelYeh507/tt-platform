import type { NextConfig } from "next";

/**
 * On the published build, every dashboard route redirects to the landing page.
 *
 * Without this the deploy contradicts its own premise. The owner's decision on
 * 2026-08-17 is that the published site is a marketing page with NO real
 * features, but the App Router still builds all ten section 9 routes, and the
 * build was verified serving `/dashboard/matches` as 15.5 KB of prerendered
 * HTML carrying the full workbench nav. With `NEXT_PUBLIC_API_URL` unset every
 * one of those is a dead end, and a crawler that finds them indexes a broken
 * product.
 *
 * This is a routing rule rather than a `redirect()` inside the dashboard layout
 * because it fires before anything renders and it catches `/dashboard` itself
 * as well as its children. The routes are still BUILT; they are simply
 * unreachable, which is what matters.
 *
 * Locally the flag is unset, the list is empty, and nothing about the app
 * changes.
 */
const isPublicSite = process.env.NEXT_PUBLIC_PUBLIC_SITE === "1";

const nextConfig: NextConfig = {
  async redirects() {
    if (!isPublicSite) return [];
    return [
      // 307 rather than 308: the published site having no dashboard is a
      // property of THIS deployment, not a permanent fact about the URL, and a
      // permanent redirect is cached by browsers in a way that would follow a
      // developer home from the marketing site to localhost.
      { source: "/dashboard", destination: "/", permanent: false },
      { source: "/dashboard/:path*", destination: "/", permanent: false },
    ];
  },
};

export default nextConfig;
