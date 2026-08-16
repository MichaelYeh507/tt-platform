"use client";

import { useEffect, useState } from "react";
import { useTheme } from "next-themes";
import { Moon, Sun } from "lucide-react";

export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  // The server does not know the browser's theme, so rendering the real icon
  // before mount produces a hydration mismatch. A placeholder of the same size
  // keeps the nav from reflowing when the real one arrives. The aria-label is
  // gated the same way: it read resolvedTheme directly and was the one
  // attribute still mismatching on every page load.
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  const dark = resolvedTheme === "dark";

  return (
    <button
      type="button"
      onClick={() => setTheme(dark ? "light" : "dark")}
      aria-label={
        mounted
          ? dark
            ? "Switch to light theme"
            : "Switch to dark theme"
          : "Toggle theme"
      }
      className="grid size-8 place-items-center rounded-control text-ink-muted transition-colors hover:bg-fill hover:text-ink "
    >
      {mounted ? (
        dark ? (
          <Sun className="size-4" />
        ) : (
          <Moon className="size-4" />
        )
      ) : (
        <span className="size-4" />
      )}
    </button>
  );
}
