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
import { useSession } from "@/lib/useSession";
import { getSupabase } from "@/lib/supabase";

function Row({ term, value }: { term: string; value: string }) {
  return (
    <div className="flex flex-wrap justify-between gap-3 py-2.5">
      <dt className="text-sm text-zinc-500">{term}</dt>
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
      <div className="mx-auto max-w-md px-6 py-24 text-sm text-zinc-500">
        Supabase is not configured. Set NEXT_PUBLIC_SUPABASE_URL and
        NEXT_PUBLIC_SUPABASE_ANON_KEY in frontend/.env.local.
      </div>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to see settings" />;

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
      </header>

      <section className="mt-8">
        <h2 className="text-sm font-semibold tracking-tight">Profile</h2>
        <dl className="mt-3 divide-y divide-zinc-100 rounded-xl border border-zinc-200 px-4 dark:divide-zinc-900 dark:border-zinc-800">
          <Row term="Signed in as" value={session.user.email ?? "unknown"} />
          <Row
            term="Role"
            value={String(session.user.role ?? "authenticated")}
          />
        </dl>
        <button
          type="button"
          onClick={() => setSigningOut(true)}
          className="mt-4 rounded-lg border border-zinc-200 px-3 py-1.5 text-sm text-zinc-600 transition-colors hover:bg-zinc-50 dark:border-zinc-800 dark:text-zinc-400 dark:hover:bg-zinc-900"
        >
          Sign out
        </button>
      </section>

      <section className="mt-10">
        <h2 className="text-sm font-semibold tracking-tight">Models</h2>
        <p className="mt-1 text-[11px] leading-relaxed text-zinc-500">
          The configuration the published measurements were computed with.
        </p>
        <dl className="mt-3 divide-y divide-zinc-100 rounded-xl border border-zinc-200 px-4 dark:divide-zinc-900 dark:border-zinc-800">
          <Row term="Ball detection" value="segformerpp_b2" />
          <Row term="Comparison detector" value="wasb" />
          <Row term="3D uplift" value="UpliftingTableTennis, zero shot" />
          <Row term="Pose" value="not chosen" />
        </dl>

        <div className="mt-4 flex gap-2.5 rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
          <Info
            className="mt-0.5 size-4 shrink-0 text-zinc-400"
            aria-hidden
          />
          <p className="text-[11px] leading-relaxed text-zinc-500">
            These are not switchable from here. Every published rate names the
            frozen frame set it was computed over, and changing the detector
            underneath would leave those numbers describing a pipeline that no
            longer exists. Swapping an engine is a worker side configuration
            change followed by a fresh evaluation run, not a preference.
          </p>
        </div>
      </section>
    </div>
  );
}
