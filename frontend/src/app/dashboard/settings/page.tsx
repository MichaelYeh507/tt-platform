"use client";

/**
 * `/dashboard/settings`. Profile and model selection, per spec section 9.
 *
 * **Model selection is shown and not offered, and that is the honest state.**
 * The engines are swappable by config on the worker side, but every measurement
 * this project has published was computed with one configuration, and an
 * `eval_runs` row names the frame set it was computed over rather than a model
 * a reader can change afterwards. A picker here would let somebody switch the
 * detector and keep looking at numbers produced by the previous one.
 *
 * So this page reports the configuration that produced the measurements, and
 * the writable part is the profile.
 */

import { useEffect, useState } from "react";
import { Info } from "lucide-react";

import { SignIn } from "@/components/SignIn";
import {
  AmbientBackdrop,
  Button,
  Card,
  PageShell,
  SectionHeading,
} from "@/components/ui";
import { useSession } from "@/lib/useSession";
import { getSupabase } from "@/lib/supabase";

function Row({ term, value }: { term: string; value: string }) {
  return (
    <div className="flex flex-wrap justify-between gap-3 py-2.5">
      <dt className="text-sm text-ink-muted">{term}</dt>
      <dd className="font-mono text-sm">{value}</dd>
    </div>
  );
}

export default function SettingsPage() {
  const { session, ready, configured } = useSession();
  const [signingOut, setSigningOut] = useState(false);

  useEffect(() => {
    if (!signingOut) return;
    void getSupabase().auth.signOut();
  }, [signingOut]);

  if (!configured) {
    return (
      <PageShell className="max-w-md text-sm text-ink-muted">
        Supabase is not configured. Set NEXT_PUBLIC_SUPABASE_URL and
        NEXT_PUBLIC_SUPABASE_ANON_KEY in frontend/.env.local.
      </PageShell>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to see settings" />;

  return (
    <PageShell className="max-w-3xl">
      <AmbientBackdrop strength="dim" />
      <header>
        <p className="cul-slug text-accent">Account and configuration</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">Settings</h1>
      </header>

      <div className="cul-netline mt-6 h-px w-full opacity-60" aria-hidden />

      <section className="mt-6">
        <SectionHeading title="Profile" />
        <Card pad="none" className="mt-3">
          <dl className="divide-y divide-line px-4">
            <Row term="Signed in as" value={session.user.email ?? "unknown"} />
            <Row
              term="Role"
              value={String(session.user.role ?? "authenticated")}
            />
          </dl>
        </Card>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="mt-4"
          onClick={() => setSigningOut(true)}
        >
          Sign out
        </Button>
      </section>

      <section className="mt-10">
        <SectionHeading
          title="Models"
          note="The configuration the published measurements were computed with."
        />
        <Card pad="none" className="mt-3">
          <dl className="divide-y divide-line px-4">
            <Row term="Ball detection" value="segformerpp_b0" />
            <Row
              term="Candidates measured, no swap earned"
              value="segformerpp_b2, wasb"
            />
            <Row term="3D uplift" value="UpliftingTableTennis, zero shot" />
            <Row term="Pose" value="keypointrcnn_resnet50_fpn" />
          </dl>
        </Card>

        <Card pad="none" className="mt-4 flex-row gap-2.5 p-4">
          <Info
            className="mt-0.5 size-4 shrink-0 text-ink-faint"
            aria-hidden
          />
          <p className="text-[11px] leading-relaxed text-ink-muted">
            These are not switchable from here. Every published rate names the
            frozen frame set it was computed over, and changing the detector
            underneath would leave those numbers describing a pipeline that no
            longer exists. Swapping an engine is a worker side configuration
            change followed by a fresh evaluation run, not a preference.
          </p>
        </Card>
      </section>
    </PageShell>
  );
}
