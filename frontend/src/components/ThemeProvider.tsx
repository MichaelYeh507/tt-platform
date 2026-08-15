"use client";

import { ThemeProvider as NextThemeProvider } from "next-themes";

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  return (
    <NextThemeProvider
      attribute="class"
      defaultTheme="system"
      enableSystem
      // Transitions on a theme swap animate every colour on the page at once,
      // which reads as a flash rather than as a change.
      disableTransitionOnChange
    >
      {children}
    </NextThemeProvider>
  );
}
