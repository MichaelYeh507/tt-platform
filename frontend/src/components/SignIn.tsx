"use client";

/**
 * The magic link form, shared by every surface behind the login.
 *
 * `note` is where a surface says why it wants an account, because "sign in" on
 * a page of public measurements is a fair thing for a visitor to question.
 */

import { useState } from "react";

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
      <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
      {note && (
        <p className="mt-2 text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
          {note}
        </p>
      )}

      {sent ? (
        <p className="mt-6 text-sm text-zinc-600 dark:text-zinc-300">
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
            className="flex-1 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm outline-none placeholder:text-zinc-400 focus:ring-2 focus:ring-zinc-900/10 dark:border-zinc-800 dark:bg-zinc-900 dark:focus:ring-zinc-100/10"
          />
          <button className="rounded-lg bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-zinc-700 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300">
            Send link
          </button>
        </form>
      )}

      {error && (
        <p className="mt-4 text-sm text-rose-600 dark:text-rose-400">{error}</p>
      )}
    </div>
  );
}
