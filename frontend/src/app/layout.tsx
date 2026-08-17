import type { Metadata } from "next";
import { Bebas_Neue, Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { ThemeProvider } from "@/components/ThemeProvider";
import { IS_PUBLIC_SITE, siteUrl } from "@/lib/site";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

// The display voice, for the hero wordmark and nothing routine: a condensed
// broadcast grotesque, the type language of sports packages. The mono stays
// the voice of measured values; borrowing it for display was muddling both.
const bebas = Bebas_Neue({
  variable: "--font-bebas",
  weight: "400",
  subsets: ["latin"],
});

/**
 * The description is the product's one claim about itself and it carries no
 * figure, which is deliberate: a share card is the least correctable surface
 * there is, and a number in it would be frozen prose that no `eval_runs` row
 * backs. `opengraph-image.tsx` is generated from this same palette and wording
 * so the card cannot disagree with the page.
 *
 * `robots` is set from the build flag because a preview or a local server is not
 * a website. `app/robots.ts` states the same thing at the crawler level; this
 * one travels in the HTML, which is what a scraper that ignores robots.txt sees.
 */
export const metadata: Metadata = {
  metadataBase: new URL(siteUrl()),
  title: "Edgeball",
  description:
    "Table tennis broadcast analysis. Every rate carries a denominator or is "
    + "returned gated.",
  applicationName: "Edgeball",
  alternates: { canonical: "/" },
  openGraph: {
    type: "website",
    siteName: "Edgeball",
    url: "/",
    title: "Edgeball",
    description:
      "Table tennis broadcast analysis for coaches and analysts. Every rate "
      + "carries a denominator or is returned gated.",
  },
  twitter: {
    card: "summary_large_image",
    title: "Edgeball",
    description:
      "Table tennis broadcast analysis for coaches and analysts. Every rate "
      + "carries a denominator or is returned gated.",
  },
  robots: IS_PUBLIC_SITE
    ? { index: true, follow: true }
    : { index: false, follow: false },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // suppressHydrationWarning because next-themes writes the class on <html>
    // before React hydrates, which is deliberate: it is what stops a flash of
    // the wrong theme, and it is the one attribute allowed to differ.
    <html
      lang="en"
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} ${bebas.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  );
}
