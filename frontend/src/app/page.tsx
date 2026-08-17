"use client";

/**
 * The homepage, and on the deployed build the whole site.
 *
 * History, because the reading order has changed three times and each change
 * had a reason. Until 2026-08-15 this was a bare redirect to the evidence page.
 * Until 2026-08-16 it led with the headline claims, which made the front door a
 * smaller copy of the evidence page. Then it became a cinematic hero with the
 * matches next and a slim claims strip closing. On 2026-08-17 the owner decided
 * the PUBLISHED site is a marketing page with no real features, so the
 * marketing body was added and the hero was replaced.
 *
 * **Two builds, one route.** `IS_PUBLIC_SITE` is a build flag, not a session
 * check. On the deployed build it is 1, no Supabase or API environment ships,
 * and this page is nav plus hero plus how-it-works plus features plus CTA plus
 * footer. Locally it is unset and the page keeps the app front door: the
 * workbench nav, and the matches and claims a signed in reader can actually
 * read. The marketing body renders in both, because it describes what is built
 * and is true either way.
 *
 * **Why a dedicated flag** rather than gating on `supabaseConfigured()`, which
 * would be equivalent today and need no new variable: it would overload "auth
 * is configured" to also mean "this is the marketing build". A stranger's fresh
 * clone would then see the marketing shell until they set up Supabase, which
 * contradicts docs/home.jpg, and the day a Sign in door ships the deployed nav
 * would silently flip to the full workbench with no API behind it.
 *
 * **No numbers when public.** The deployed build has no API, so the claims and
 * matches sections are not merely empty, they are absent. See PublicSections
 * for why quoting a frozen figure instead was rejected.
 */

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { ArrowRight } from "lucide-react";

import { DashboardNav } from "@/components/DashboardNav";
import { PublicNav } from "@/components/PublicNav";
import { ClaimCard } from "@/components/Claim";
import {
  CtaBand,
  Features,
  HowItWorks,
  SiteFooter,
} from "@/components/PublicSections";
import {
  AmbientBackdrop,
  Button,
  Card,
  CardTitle,
  PageShell,
  Rise,
  SectionHeading,
  SkeletonCards,
  Stagger,
  Stat,
} from "@/components/ui";
import { ApiError, api, type Match } from "@/lib/api";
import { type Claim } from "@/lib/claim";
import { IS_PUBLIC_SITE, REPO_URL } from "@/lib/site";
import { useSession } from "@/lib/useSession";

/**
 * The hero is dynamically imported with SSR off.
 *
 * `three` is the heaviest dependency on this page by a wide margin, and a
 * marketing page's first paint must not wait on it: the copy and the CTA are
 * the pitch, the geometry is decoration. The fallback holds the hero's height so
 * the page does not jump when the scene arrives.
 */
const HeroThree = dynamic(
  () => import("@/components/HeroThree").then((m) => m.HeroThree),
  {
    ssr: false,
    loading: () => (
      <section className="relative flex min-h-[85vh] w-full items-start justify-center" />
    ),
  },
);

export default function Home() {
  const { session, ready, configured } = useSession();
  const [claims, setClaims] = useState<Claim[]>([]);
  const [matches, setMatches] = useState<Match[]>([]);
  const [error, setError] = useState<string | null>(null);
  // False until the first fetch settles either way. While false the grids show
  // skeletons, because a heading over an empty grid reads as a broken page for
  // however long two round trips take.
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    if (IS_PUBLIC_SITE || !session) return;
    try {
      const [headline, listed] = await Promise.all([
        api.headlineClaims(),
        api.listMatches(),
      ]);
      setClaims(headline);
      setMatches(listed);
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : String(caught));
    } finally {
      setLoaded(true);
    }
  }, [session]);

  useEffect(() => {
    const timer = setTimeout(() => void load(), 0);
    return () => clearTimeout(timer);
  }, [load]);

  return (
    <>
      {IS_PUBLIC_SITE ? <PublicNav /> : <DashboardNav />}

      <HeroThree>
        {/* Copy in the upper third; the lower half of the frame stays clear so
            the assembly gets the screen. */}
        <div className="mx-auto max-w-3xl px-6 pb-40 pt-20 text-center sm:pt-24">
          {/* The broadcast package: slug kicker, condensed display wordmark,
              Geist for the copy. The mono stays the voice of measured values
              and does not speak at display size. */}
          <p className="cul-slug text-accent">Broadcast analysis</p>
          <h1 className="font-display mt-3 text-7xl uppercase leading-none tracking-[0.04em] sm:text-8xl">
            Edge<span className="text-accent">ball</span>
          </h1>
          <p className="mt-4 text-lg text-ink-muted">
            Table tennis broadcast analysis for coaches and analysts.
          </p>

          <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
            {IS_PUBLIC_SITE ? (
              <>
                <Button asChild variant="primary" size="lg">
                  <a href="#how">
                    How it works
                    <ArrowRight className="size-4" aria-hidden />
                  </a>
                </Button>
                <Button asChild variant="secondary" size="lg">
                  <a href={REPO_URL}>View the repo</a>
                </Button>
              </>
            ) : (
              ready &&
              configured && (
                <>
                  <Button asChild variant="primary" size="lg">
                    <Link href="/dashboard/matches">
                      Browse matches
                      <ArrowRight className="size-4" aria-hidden />
                    </Link>
                  </Button>
                  <Button asChild variant="secondary" size="lg">
                    <Link href="/dashboard/evidence">See the evidence</Link>
                  </Button>
                </>
              )
            )}
          </div>
        </div>
      </HeroThree>

      <div className="relative">
        <AmbientBackdrop strength="dim" />

        {/* The developer message is for a developer. On the published build it
            would tell a visitor to edit frontend/.env.local, which is nonsense
            addressed to the wrong reader. */}
        {!IS_PUBLIC_SITE && !configured && (
          <p className="mx-auto max-w-md pt-8 text-center text-sm text-ink-muted">
            Supabase is not configured. Set NEXT_PUBLIC_SUPABASE_URL and
            NEXT_PUBLIC_SUPABASE_ANON_KEY in frontend/.env.local.
          </p>
        )}

        <HowItWorks />
        <Features />

        {/* Signed in, and only on a build with an API behind it: the footage
            first, then the numbers as a slim strip that points at the evidence
            page rather than reprinting it. */}
        {!IS_PUBLIC_SITE && session && (
          <PageShell>
            {error && (
              <p className="mx-auto max-w-xl rounded-control bg-alarm-soft px-4 py-3 text-center text-sm text-alarm">
                {error}
              </p>
            )}

            <section className="mt-4">
              <SectionHeading
                title="Matches"
                note="One card per broadcast, counts only. Rates live behind the evidence gate."
                actions={
                  <Button asChild variant="ghost" size="sm">
                    <Link href="/dashboard/matches">
                      All matches
                      <ArrowRight className="size-3.5" aria-hidden />
                    </Link>
                  </Button>
                }
              />
              {loaded ? (
                <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  {matches.slice(0, 4).map((match) => (
                    <Card key={match.id} interactive pad="none">
                      <Link
                        href={`/dashboard/matches/${match.id}`}
                        className="flex h-full flex-col gap-4 p-5"
                      >
                        <CardTitle>{match.title}</CardTitle>
                        <div className="grid grid-cols-2 gap-3">
                          <Stat label="Rallies" value={match.rally_count} />
                          <Stat label="Bounces" value={match.bounce_count} />
                        </div>
                      </Link>
                    </Card>
                  ))}
                </div>
              ) : (
                <SkeletonCards
                  count={4}
                  className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
                  cardClassName="h-32"
                />
              )}
            </section>

            <section className="mt-14">
              <SectionHeading
                title="The numbers"
                note="The pooled claims, gated ones included. The full table, strata and all, is the evidence page's job."
                actions={
                  <Button asChild variant="ghost" size="sm">
                    <Link href="/dashboard/evidence">
                      The evidence
                      <ArrowRight className="size-3.5" aria-hidden />
                    </Link>
                  </Button>
                }
              />
              {loaded ? (
                <Stagger className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  {claims.map((claim) => (
                    <Rise key={claim.metric}>
                      <ClaimCard claim={claim} />
                    </Rise>
                  ))}
                </Stagger>
              ) : (
                <SkeletonCards
                  count={6}
                  className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
                  cardClassName="h-44"
                />
              )}
            </section>
          </PageShell>
        )}

        <CtaBand />
        <SiteFooter />
      </div>
    </>
  );
}
