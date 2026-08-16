"use client";

/**
 * The magic link form, shared by every surface behind the login.
 *
 * `note` is where a surface says why it wants an account, because "sign in" on
 * a page of public measurements is a fair thing for a visitor to question.
 */

import { useState } from "react";

import { AmbientBackdrop, Button, Card } from "@/components/ui";
import { getSupabase } from "@/lib/supabase";

export function SignIn({ title, note }: { title: string; note?: string }) {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    const { error: caught } = await getSupabase().auth.signInWithOtp({
      email,
      options: { emailRedirectTo: window.location.href },
    });
    if (caught) setError(caught.message);
    else setSent(true);
  };

  return (
    <div className="mx-auto max-w-md px-6 py-24">
      {/* The arrival moment, so the backdrop runs at full strength here. */}
      <AmbientBackdrop strength="full" />
      <Card pad="lg">
        <p className="cul-slug text-accent">Edgeball</p>
        <h1 className="mt-2 text-xl font-semibold tracking-tight">{title}</h1>
        {note && (
          <p className="mt-2 text-sm leading-relaxed text-ink-muted">
            {note}
          </p>
        )}

        {sent ? (
          <p className="mt-6 text-sm text-ink-muted">
            Check {email} for a sign-in link.
          </p>
        ) : (
          <form onSubmit={submit} className="mt-6 flex gap-2">
            <input
              type="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@example.com"
              className="min-w-0 flex-1 rounded-control border border-line-strong bg-surface-2 px-3 py-2 text-sm text-ink outline-none placeholder:text-ink-faint focus:border-accent"
            />
            <Button type="submit" variant="primary" size="lg">
              Send link
            </Button>
          </form>
        )}

        {error && (
          <p className="mt-4 text-sm text-alarm">{error}</p>
        )}
      </Card>
    </div>
  );
}
