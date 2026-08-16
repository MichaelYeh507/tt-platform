---
name: Edgeball
description: Table tennis broadcast analysis where every number carries its denominator
colors:
  arena-black: "#08090c"
  panel-night: "#0e1014"
  panel-raised: "#171a20"
  recessed-fill: "#1b1f26"
  hairline: "#23272f"
  hairline-strong: "#333945"
  chalk: "#eef1f6"
  chalk-muted: "#98a1b0"
  chalk-faint: "#7d8794"
  spotlight-cyan: "#22d3ee"
  spotlight-cyan-ink: "#04131a"
  caution-amber: "#fbbf24"
  alarm-rose: "#fb7185"
typography:
  headline:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "28px"
    fontWeight: 600
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 600
    letterSpacing: "0.12em"
  body:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "10px"
    fontWeight: 500
    letterSpacing: "0.14em"
  readout:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontSize: "36px"
    fontWeight: 400
    letterSpacing: "-0.02em"
rounded:
  control: "0.5rem"
  card: "0.875rem"
  panel: "1.25rem"
components:
  card-material:
    backgroundColor: "color-mix(in oklab, #0e1014 82%, transparent)"
    rounded: "{rounded.card}"
    padding: "20px"
  readout-well:
    backgroundColor: "color-mix(in oklab, #08090c 55%, transparent)"
    rounded: "{rounded.control}"
    padding: "12px 16px"
  badge:
    backgroundColor: "{colors.recessed-fill}"
    textColor: "{colors.chalk-muted}"
    rounded: "9999px"
    padding: "4px 10px"
---

# Design System: Edgeball

## Overview

**Creative North Star: "Court Under Lights"**

Chosen by the project owner 2026-08-15, over a recommended quieter
alternative, with the trade named: the sport's atmosphere leads. Every surface
is a moment in a dark arena. Photographic ground, one cold light source,
haze in the beam; the interface floats over that scene as lit glass. It should
feel like standing at the barrier of a night session, holding a broadcast
instrument.

The counterweight is non-negotiable and is what keeps this from becoming a
promo site: the atmosphere never carries information and the data never
decorates. Numbers stay mono, tabular, and attached to their denominators.
Where data is dense, the lights dim; the scene runs at full strength only on
arrival surfaces. The product's entire argument is that its numbers are
honest, so the imagery may set the mood but only a measurement may make a
claim.

**Key Characteristics:**
- Photographic arena dark as the ground; glass panels lit by hairline
  gradient edges, inset speculars and recessed readout wells
- One accent, spotlight cyan, spent exclusively on measurement, live states,
  and the ball
- Mono tabular numerals everywhere a quantity appears, with denominator and
  interval beside the value
- The table as a recurring motif: heatmaps drawn as a lit table from above,
  timeline rails like the net line
- Motion is atmospheric and slow, or data-driven and meaningful; chrome never
  animates for its own sake

## Colors

A night arena palette: near-black grounds, chalk-white text, one spotlight
accent. Dark is canonical; the light theme exists and swaps at the token
layer in `frontend/src/app/globals.css`, which is the normative source these
hexes were extracted from (light values live there).

### Primary
- **Spotlight Cyan** (#22d3ee): the measured, the live, and the ball itself.
  The ball marker on footage, the measured state chip, the lit edge of a
  measured card, the accent half of the wordmark. Never used decoratively.

### Neutral
- **Arena Black** (#08090c): the page ground and the darkest well floor.
- **Panel Night** (#0e1014) and **Panel Raised** (#171a20): panel fills,
  usually at 82 percent opacity under backdrop blur.
- **Recessed Fill** (#1b1f26): chips, tracks, and regions that read as cut in.
- **Hairline** (#23272f) / **Hairline Strong** (#333945): separation and
  interactive enclosure.
- **Chalk** (#eef1f6), **Chalk Muted** (#98a1b0), **Chalk Faint** (#7d8794):
  the three and only three text weights.

### Tertiary
- **Caution Amber** (#fbbf24): reserved for exactly one thing, the single
  recorded unvalidated metric (`in_flight_speed`). Spending amber elsewhere
  destroys its meaning.
- **Alarm Rose** (#fb7185): failures of jobs and requests. Never a
  measurement.

### Named Rules
**The Denominator Rule.** No number renders without the denominator it was
computed over and its interval, or renders as the gated shape with the count
of labels standing between it and existing. The median boundary offset is in
frames and must never render as a percentage. This rule outranks every
aesthetic instinct in this file.

**The One Spotlight Rule.** Cyan means measured or live, amber means
unvalidated, rose means failed. No accent is ever spent on decoration, and a
chart uses the one sequential blue ramp in `globals.css`, never a rainbow.

**The Lights Serve the Match Rule.** Atmosphere runs at full strength only on
arrival surfaces (home, sign in, matches index) and dims or vanishes behind
dense data. Imagery never sits behind a table of intervals. All photographic
imagery is generated by us; corpus frames and other people's photography are
unshippable.

## Typography

**Display/Body Font:** Geist (system-ui fallback)
**Readout/Data Font:** Geist Mono (ui-monospace fallback)

**Character:** one quiet grotesque for words, one mono for anything counted.
The pairing is deliberately plain so the footage and the numbers carry the
drama. Section titles and labels run uppercase with wide tracking, like
broadcast lower-third slugs.

### Hierarchy
- **Headline** (600, 28px, tight): page titles.
- **Title** (600, 14px, tracked caps): section headings, always with a note
  line under them saying what the section does and does not claim.
- **Readout** (mono, 36 to 40px, tabular): the value slot of a claim or stat.
  Never animates its own value; a number is right immediately or absent.
- **Body** (400, 14px, 1.6): prose and rationales.
- **Label** (500, 10 to 11px, tracked caps, chalk-faint): slot labels,
  readout captions, keyboard hints.

## Layout

Max width 80rem (7xl) with a wide variant for the match page. One gutter
system from `PageShell`; sections separated by 3rem with `SectionHeading`
carrying an explanatory note. Data-dense surfaces are grids of cards at
minimum 16rem columns; the match page is a 2.4:1 split of stage against rail.
Mobile stacks in source order and every wide element scrolls inside its own
container rather than the page.

## Elevation & Depth

Layered glass over a photographic or gradient ground, expressed by the
`.mat-panel` stack in `globals.css` (the normative source): translucent fill,
backdrop blur with saturation, inset specular top edge, inner accent glow,
accent-tinted drop shadow, a top sheen pseudo-element, and a 0.5px gradient
hairline via mask-composite. Gated variants keep every layer but spend no
accent on their edge. Values (numbers) sit in recessed wells cut into the
glass. Depth communicates what is interactive and what is measured; it never
ranks importance by shadow size.

## Shapes

Three radii and only three: control 0.5rem, card 0.875rem, panel 1.25rem,
plus full for chips and dots. A fourth radius arriving at a call site is a
defect. Corners are soft but not friendly; this is an instrument, not a toy.
Hatched textures mark reserved space (a gated well); ticks mark counted
progress (labels toward a gate), never a filled bar that could read as a rate.

## Components

Everything visual is built from `frontend/src/components/ui/` and adding a
variant there is right where a one-off className at a call site is wrong.
`ClaimCard` is the only component that renders a measured number and has
three designed states: measured (accent-lit edge, value in a well with
denominator beside it, interval and method under), gated (same mass, hatched
well showing have-of-need, tick gauge, rationale), and no_interval (plain
well showing n, no estimate). `Stat` renders counts and throws in development
if handed a rate without an `of`. Buttons: primary (accent fill), secondary
(glass), ghost (bare); transport controls mirror keyboard actions and teach
their key in the tooltip. Skeletons pulse and are featureless, deliberately
unlike gated cards: one means still asking, the other means not measurable
yet.

## Do's and Don'ts

**Do**
- Extend the token roles in `globals.css` when a new colour is needed; the
  two themes swap in one place.
- Draw model output as model output: the ball marker, the coming skeleton
  overlay, and the 3D paths render faithfully, sub-floor segments and all,
  with captions saying what bounds them.
- Design empty states as deliberate (the players page precedent) and loading
  states as skeletons.
- Respect `prefers-reduced-motion`: every animated thing must be correct at
  rest.
- Generate imagery in the Court Under Lights world: dark arenas, single cold
  light, equipment macro, no people, no text, no real branding.

**Don't**
- Never render, suggest, or scaffold: shot quality scores, technique
  efficiency, player similarity, matchup recommendations, win probability,
  form ratings, or any composite index. These are banned by name in
  CLAUDE.md hard rule 2 and appear in competitor references as traps.
- Never change logic in `frontend/src/components/Claim.tsx`,
  `frontend/src/lib/claim.ts`, or `frontend/src/components/charts/`; only
  their classNames may move. If a claim test fails during a styling change,
  the change is wrong.
- Never install a second design system, a `tailwind.config.js`, or a
  `components.json`; Tailwind v4 here is CSS-first on the existing tokens.
- Never put motion or imagery behind dense data, animate a number toward its
  value, or let a chart use more than the one sequential ramp.
- Never ship other people's imagery (corpus frames, Dribbble shots, WTT or
  branded photography); inspiration lives outside the repo.
