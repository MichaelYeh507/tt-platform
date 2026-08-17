import type { MetadataRoute } from "next";

import { siteUrl } from "@/lib/site";

/**
 * One page, because the published site is one page.
 *
 * This exists because `robots.ts` names a sitemap, and a robots file pointing at
 * a 404 is worse than no sitemap at all. The dashboard routes are deliberately
 * absent: they redirect on this build and are disallowed to crawlers, so listing
 * them would contradict both.
 */
export default function sitemap(): MetadataRoute.Sitemap {
  return [
    {
      url: siteUrl(),
      lastModified: new Date(),
      changeFrequency: "monthly",
      priority: 1,
    },
  ];
}
