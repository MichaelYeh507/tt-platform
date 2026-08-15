"use client";

import { ThemeProvider as NextThemeProvider } from "next-themes";

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  return (
    // Dark by default rather than following the system, decided 2026-08-14.
    // The footage is the subject and it is dark, so a light chrome around a
    // 1080p broadcast frame fights it. `enableSystem` stays on, so a reader who
    // has expressed a preference still gets it; what changes is the default for
    // someone who has not, which was previously whatever their OS said.
    <NextThemeProvider
      attribute="class"
      defaultTheme="dark"
      enableSystem
      // Transitions on a theme swap animate every colour on the page at once,
      // which reads as a flash rather than as a change.
      disableTransitionOnChange
    >
      {children}
    </NextThemeProvider>
  );
}
