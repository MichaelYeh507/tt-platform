"use client";

/**
 * The homepage. Until 2026-08-15 this was a bare redirect to the evidence
 * page; until 2026-08-16 it led with the headline claims, which made the
 * front door a smaller copy of the evidence page. The owner's direction is a
 * hero page that looks the part, so the reading order changed: a full bleed
 * cinematic hero carries the product's one claim about itself, the matches
 * come next as the footage-first invitation, and the numbers close the page
 * as a slim strip that points at the evidence page instead of duplicating
 * it. The differentiator paragraph came off the hero on the owner's call
 * (2026-08-16): the footage is the hero, the copy is a title card, and the
 * honesty argument lives where the numbers live, on the claims strip and
 * the evidence page.
 *
 * The hero's background is a generated arena loop, an authored product asset
 * under amended hard rule 4, with the committed arena still as its poster,
 * so the page renders identically while the loop is absent or loading.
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

      {/* The hero: full bleed, cinematic, the footage's stage as the ground.
          The video is decorative (aria-hidden, muted, no controls) and its
          poster is the committed arena still, so nothing here depends on the
          loop existing. Dark theme only, like the ambient backdrop: the
          light theme keeps the plain ground rather than a dark video slab. */}
      <section className="relative flex min-h-[85vh] w-full items-start justify-center overflow-hidden">
        <div aria-hidden className="absolute inset-0 hidden dark:block">
          <video
            className="size-full object-cover"
            autoPlay
            muted
            loop
            playsInline
            poster="/ambient-arena.webp"
          >
            <source src="/hero-loop.mp4" type="video/mp4" />
          </video>
          {/* A light scrim: just enough for the copy up top, and the bottom
              fades to the page ground so the hero hands over rather than
              ending. The footage is the hero; the scrim must not win. */}
          <div className="absolute inset-0 bg-gradient-to-b from-black/45 via-transparent to-surface-0" />
        </div>

        {/* Copy in the upper third, under the spotlight; the lower half of
            the frame stays clear so the table and the arena floor get the
            screen. */}
        <div className="relative z-10 mx-auto max-w-3xl px-6 pb-40 pt-20 text-center sm:pt-24">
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

          {ready && configured && (
            <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
              <Button asChild variant="primary" size="lg">
                <Link href="/dashboard/matches">
                  Browse matches
                  <ArrowRight className="size-4" aria-hidden />
                </Link>
              </Button>
              <Button asChild variant="secondary" size="lg">
                <Link href="/dashboard/evidence">See the evidence</Link>
              </Button>
            </div>
          )}
        </div>
      </section>

      <PageShell className="relative">
        <AmbientBackdrop strength="dim" />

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

        {/* Signed in: the footage first, because the hero already made the
            claim about claims; then the numbers as a slim strip that points
            at the evidence page rather than reprinting it. */}
        {session && (
          <>
            {error && (
              <p className="mx-auto mt-8 max-w-xl rounded-control bg-alarm-soft px-4 py-3 text-center text-sm text-alarm">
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
          </>
        )}
      </PageShell>
    </>
  );
}
