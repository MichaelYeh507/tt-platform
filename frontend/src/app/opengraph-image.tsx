import { ImageResponse } from "next/og";

/**
 * The social card, generated at build time rather than committed as a file.
 *
 * A screenshot would be the obvious approach and is the wrong one here: the
 * project already has a stale one. `docs/home.jpg` shows the video hero that
 * the three.js assembly replaced on 2026-08-17, and a committed card would rot
 * the same way the moment the hero changes again. Generating it from the same
 * palette and wording as the page means it cannot disagree with the page.
 *
 * It is also authored by this project, which is what hard rule 4's amendment
 * requires, and it carries no numbers, which is what the owner's no-figures
 * decision requires. Both hold by construction rather than by review.
 *
 * The palette is inlined from globals.css dark theme because satori resolves no
 * CSS custom properties.
 */

export const size = { width: 1200, height: 630 };
export const contentType = "image/png";
export const alt =
  "Edgeball: table tennis broadcast analysis for coaches and analysts";

const ACCENT = "#22d3ee";
const SURFACE_0 = "#08090c";
const INK = "#eef1f6";
const INK_MUTED = "#98a1b0";

export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          background: SURFACE_0,
          // Stands in for the hero's pool of light. satori supports gradients
          // but not filters, so this is the whole atmosphere.
          backgroundImage: `radial-gradient(900px 480px at 50% 78%, rgba(34,211,238,0.20), rgba(34,211,238,0.05) 45%, rgba(8,9,12,0) 70%)`,
        }}
      >
        <div
          style={{
            fontSize: 22,
            letterSpacing: 8,
            color: ACCENT,
            textTransform: "uppercase",
            display: "flex",
          }}
        >
          Broadcast analysis
        </div>

        <div
          style={{
            display: "flex",
            marginTop: 18,
            fontSize: 132,
            fontWeight: 700,
            letterSpacing: -2,
            lineHeight: 1,
          }}
        >
          <span style={{ color: INK }}>EDGE</span>
          <span style={{ color: ACCENT }}>BALL</span>
        </div>

        <div
          style={{
            display: "flex",
            marginTop: 26,
            fontSize: 34,
            color: INK_MUTED,
          }}
        >
          Table tennis broadcast analysis for coaches and analysts.
        </div>

        {/* A schematic table, drawn as the hero draws it: the same trapezoid
            proportions, a centre line and a net. No ball, because a still card
            with a ball frozen on it reads as a claim about a trajectory. */}
        <svg width="720" height="200" viewBox="0 0 720 200" style={{ marginTop: 44 }}>
          <polygon
            points="250,20 470,20 700,160 20,160"
            fill="none"
            stroke={ACCENT}
            strokeWidth="3"
          />
          <line x1="360" y1="20" x2="360" y2="160" stroke={INK} strokeWidth="1.5" opacity="0.45" />
          <line x1="135" y1="90" x2="585" y2="90" stroke={INK} strokeWidth="2" opacity="0.5" />
        </svg>
      </div>
    ),
    size,
  );
}
