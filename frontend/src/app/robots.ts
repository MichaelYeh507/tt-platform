import type { MetadataRoute } from "next";

import { IS_PUBLIC_SITE, siteUrl } from "@/lib/site";

/**
 * Crawl rules.
 *
 * The dashboard is disallowed on the published build even though `next.config`
 * already redirects it. That is not redundancy for its own sake: the redirect
 * makes the routes unreachable for a visitor, and this keeps them out of the
 * index if the redirect is ever removed or a route is added that the pattern
 * misses. Cheap, and the failure it guards against is a search result
 * advertising a surface with no data behind it.
 *
 * Off the published build nothing is indexable, because a development server is
 * not a website.
 */
export default function robots(): MetadataRoute.Robots {
  if (!IS_PUBLIC_SITE) {
    return { rules: [{ userAgent: "*", disallow: "/" }] };
  }
  return {
    rules: [{ userAgent: "*", allow: "/", disallow: "/dashboard" }],
    sitemap: `${siteUrl()}/sitemap.xml`,
  };
}
