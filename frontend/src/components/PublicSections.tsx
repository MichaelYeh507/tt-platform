"use client";

/**
 * The published site's body: how it works, what is built, the CTA, the footer.
 *
 * **There are no numbers on this page, and that is the point.** Owner decision
 * 2026-08-17. There is no API behind the deployed build, so any rate here would
 * be hardcoded prose that no `eval_runs` row backs and nothing invalidates when
 * a metric is re-measured. Worse, a marketing page cannot carry
 * PHASE4-RESULTS' caveats, so rally boundary recall read without them looks
 * like a broken product, and printing only the flattering rate instead is the
 * cherry-pick this project exists to refuse. So: describe the SHAPE of the
 * evidence, link to it, and quote nothing.
 *
 * That has a second benefit worth preserving. Nothing on this page can go
 * stale. If you are tempted to add a figure here, the thing to add instead is a
 * link to the evidence surface.
 *
 * The structure is taken from a competitor's landing page (read 2026-08-17):
 * nav, full-bleed hero, numbered process, four-card features, CTA band, footer
 * naming models. The structure only. Their copy claims SAM2/EgoX flows and
 * AI-powered coaching tips, which is the invented-metrics class this project
 * defines itself against. Every line below is checkable against this repo.
 */

import Link from "next/link";
import { ArrowRight, ClipboardList, ListVideo, Ruler, Scale } from "lucide-react";

import {
  Button,
  Card,
  CardDescription,
  CardTitle,
  PageShell,
  Rise,
  SectionHeading,
  Stagger,
} from "@/components/ui";
import { CREDITS, MODELS, REPO_URL } from "@/lib/site";

/**
 * The real pipeline, one line per stage.
 *
 * Five stages, not the four the structural reference uses, because the pipeline
 * has five. The deviation is deliberate: padding or merging a stage to hit a
 * borrowed layout would make the page describe a process that does not exist.
 */
const STAGES = [
  {
    name: "Fetch",
    body:
      "A script rebuilds the corpus from public broadcast sources by "
      + "reference. No footage ships with the code, and none is ever hosted.",
  },
  {
    name: "Detect",
    body:
      "A borrowed ball detector runs on every frame. It never declines to "
      + "answer, so a marker is not evidence that a ball was there.",
  },
  {
    name: "Segment",
    body:
      "Rally starts and ends are cut from the detection track, then measured "
      + "against human labels rather than assumed to be right.",
  },
  {
    name: "Reconstruct",
    body:
      "Table coordinates through the calibration homography, bounce "
      + "placement, and a 3D scene shown with its failures intact.",
  },
  {
    name: "Measure",
    body:
      "Every rate lands in a row with its denominator and its interval, "
      + "against thresholds seeded before any result was seen.",
  },
] as const;

/** What is actually built. Counts and rates both stay off this page. */
const FEATURES = [
  {
    icon: ListVideo,
    title: "Overlay on footage",
    body:
      "The detector's own ball track drawn on the broadcast, rally by rally, "
      + "with a readout that says when a marker is not evidence.",
  },
  {
    icon: Ruler,
    title: "Rally structure and bounce placement",
    body:
      "Rallies cut from the detection track and bounces placed in table "
      + "coordinates. Bounces off the table are excluded, not clamped onto it.",
  },
  {
    icon: Scale,
    title: "Evidence, not scores",
    body:
      "Every rate carries the denominator it was computed over and the "
      + "interval around it, or arrives gated with the count of labels "
      + "standing between it and existing. There is no third way.",
  },
  {
    icon: ClipboardList,
    title: "The labeling tool",
    body:
      "Ground truth is made inside the product, not a notebook. Label sets "
      + "freeze before the harness runs, so predictions can never anchor the "
      + "labeler.",
  },
] as const;

export function HowItWorks() {
  return (
    <PageShell id="how" className="scroll-mt-16">
      <SectionHeading
        title="How it works"
        note="The pipeline as it actually runs. Each stage is a real step in this repository, not a capability claim."
      />
      <Stagger className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {STAGES.map((stage, index) => (
          <Rise key={stage.name}>
            <Card pad="lg" className="h-full gap-3">
              <span className="font-mono text-xs text-accent">
                {String(index + 1).padStart(2, "0")}
              </span>
              <CardTitle>{stage.name}</CardTitle>
              <CardDescription>{stage.body}</CardDescription>
            </Card>
          </Rise>
        ))}
      </Stagger>
    </PageShell>
  );
}

export function Features() {
  return (
    <PageShell id="features" className="scroll-mt-16">
      <SectionHeading
        title="Features"
        note="Surfaces that exist and are running. Nothing here is planned or partial."
      />
      <Stagger className="mt-6 grid gap-4 sm:grid-cols-2">
        {FEATURES.map(({ icon: Icon, title, body }) => (
          <Rise key={title}>
            <Card pad="lg" className="h-full gap-3">
              <Icon className="size-5 text-accent" aria-hidden />
              <CardTitle>{title}</CardTitle>
              <CardDescription>{body}</CardDescription>
            </Card>
          </Rise>
        ))}
      </Stagger>
    </PageShell>
  );
}

export function CtaBand() {
  return (
    <PageShell>
      <Card pad="lg" className="items-center gap-4 text-center">
        <CardTitle className="text-xl">The whole thing is public</CardTitle>
        <CardDescription className="max-w-xl">
          Clone it, run it, and check the numbers yourself. The measurements,
          the labeled ground truth they were computed against, and the
          thresholds that were seeded before any result was seen are all in the
          repository.
        </CardDescription>
        <Button asChild variant="primary" size="lg" className="mt-1">
          <a href={REPO_URL}>
            View the repository
            <ArrowRight className="size-4" aria-hidden />
          </a>
        </Button>
      </Card>
    </PageShell>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-8 border-t border-line">
      <PageShell className="grid gap-8 py-10 text-sm sm:grid-cols-3">
        <div>
          <p className="font-display text-lg uppercase leading-none tracking-[0.05em]">
            Edge<span className="text-accent">ball</span>
          </p>
          <p className="mt-2 text-ink-faint">
            Table tennis broadcast analysis for coaches and analysts.
          </p>
        </div>

        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-ink">
            Built on
          </p>
          <ul className="mt-2 space-y-1 text-ink-muted">
            {CREDITS.map((credit) => (
              <li key={credit.what}>
                {credit.what}
                <span className="text-ink-faint">
                  {" "}
                  ({credit.who}
                  {credit.where ? `, ${credit.where}` : ""})
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-ink-faint">
            The ball detector was downloaded, not trained here.
          </p>
        </div>

        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-ink">
            Models
          </p>
          <ul className="mt-2 space-y-1 font-mono text-xs text-ink-muted">
            {MODELS.map((model) => (
              <li key={model}>{model}</li>
            ))}
          </ul>
          <p className="mt-3">
            <Link href={REPO_URL} className="text-ink-muted hover:text-ink">
              Source
            </Link>
          </p>
        </div>
      </PageShell>
    </footer>
  );
}
