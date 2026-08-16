"use client";

/**
 * The homepage. Until 2026-08-15 this was a bare redirect to the evidence
 * page, whose argument was that a visitor should meet the caveats before the
 * charts. The redirect is gone but the argument is kept: for a signed in
 * viewer the first content section on this page is the headline claims,
 * gated cards included, rendered through `ClaimCard` like everywhere else.
 * The matches come after the numbers, not before.
 *
 * Signed out, this page shows no numbers at all, and that is honesty rather
 * than modesty: the evidence tables have no anonymous select policy, so an
 * unauthenticated fetch would return zero rows and render as a project with
 * no measurements. Copy describes what the product is; the numbers wait for
 * a session that can actually read them.
 */

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, ClipboardList, ListVideo, Scale } from "lucide-react";

import { DashboardNav } from "@/components/DashboardNav";
import { ClaimCard } from "@/components/Claim";
import {
  AmbientBackdrop,
  Button,
  Card,
  CardDescription,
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
import { useSession } from "@/lib/useSession";

/** What the product is, for a visitor who cannot see the numbers yet. */
const PILLARS = [
  {
    icon: Scale,
    title: "Evidence",
    body:
      "Every rate carries the denominator it was computed over and the "
      + "interval around it, or arrives gated with the count of labels "
      + "standing between it and existing. There is no third way.",
  },
  {
    icon: ListVideo,
    title: "Matches",
    body:
      "Broadcast footage with the detector's own ball track drawn on it, "
      + "rally by rally, and a readout that says when a marker is not "
      + "evidence. The 3D reconstruction is shown with its failures intact.",
  },
  {
    icon: ClipboardList,
    title: "Labeling",
    body:
      "The labeling tool is a product surface, not a notebook. Ground truth "
      + "is made here, frozen, and measured against, and the thresholds were "
      + "seeded before any result was seen.",
  },
] as const;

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
    if (!session) return;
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
      <DashboardNav />
      <PageShell className="relative">
        <AmbientBackdrop strength="full" />

        {/* The hero. The product's one claim about itself, which is a claim
            about claims. */}
        <section className="mx-auto max-w-3xl pb-4 pt-16 text-center sm:pt-24">
          <h1 className="font-mono text-4xl font-semibold tracking-tight sm:text-5xl">
            Edge<span className="text-accent">ball</span>
          </h1>
          <p className="mt-4 text-lg text-ink-muted">
            Table tennis broadcast analysis for coaches and analysts.
          </p>
          <p className="mx-auto mt-3 max-w-xl text-sm leading-relaxed text-ink-faint">
            The differentiator is not feature count. Every number on screen
            carries the denominator it was computed over, and anything not yet
            measurable says so rather than being hidden.
          </p>

          {!session && ready && (
            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <Button asChild variant="primary" size="lg">
                <Link href="/dashboard/evidence">
                  See the evidence
                  <ArrowRight className="size-4" aria-hidden />
                </Link>
              </Button>
              <Button asChild variant="secondary" size="lg">
                <Link href="/dashboard/matches">Browse matches</Link>
              </Button>
            </div>
          )}
        </section>

        {!configured && (
          <p className="mx-auto max-w-md pt-8 text-center text-sm text-ink-muted">
            Supabase is not configured. Set NEXT_PUBLIC_SUPABASE_URL and
            NEXT_PUBLIC_SUPABASE_ANON_KEY in frontend/.env.local.
          </p>
        )}

        {/* Signed out: what the product is, with no numbers, because an
            anonymous session cannot read any and fabricating the shape of
            them here would be the exact failure the product is about. */}
        {ready && !session && configured && (
          <Stagger className="mx-auto mt-12 grid max-w-5xl gap-4 sm:grid-cols-3">
            {PILLARS.map(({ icon: Icon, title, body }) => (
              <Rise key={title}>
                <Card pad="lg" className="h-full gap-3">
                  <Icon className="size-5 text-accent" aria-hidden />
                  <CardTitle>{title}</CardTitle>
                  <CardDescription>{body}</CardDescription>
                </Card>
              </Rise>
            ))}
          </Stagger>
        )}

        {/* Signed in: the numbers first, then the footage. The old root
            redirect's reading order, kept. */}
        {session && (
          <>
            {error && (
              <p className="mx-auto mt-8 max-w-xl rounded-control bg-alarm-soft px-4 py-3 text-center text-sm text-alarm">
                {error}
              </p>
            )}

            <section className="mt-12">
              <SectionHeading
                title="The numbers"
                note="Every pooled claim, gated ones included. A gated card is the gate working, not a gap."
                actions={
                  <Button asChild variant="ghost" size="sm">
                    <Link href="/dashboard/evidence">
                      All 58 rows
                      <ArrowRight className="size-3.5" aria-hidden />
                    </Link>
                  </Button>
                }
              />
              {loaded ? (
                <Stagger className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {claims.map((claim) => (
                    <Rise key={claim.metric}>
                      <ClaimCard claim={claim} />
                    </Rise>
                  ))}
                </Stagger>
              ) : (
                <SkeletonCards
                  count={6}
                  className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
                  cardClassName="h-44"
                />
              )}
            </section>

            <section className="mt-14">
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
          </>
        )}
      </PageShell>
    </>
  );
}
