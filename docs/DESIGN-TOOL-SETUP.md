# The design tool: what was tried, the guards, and the brief

Written 2026-08-14 for Open Design, rewritten 2026-08-15 when that was abandoned
and **MagicPath** was chosen. Delete it when the design pass closes; like every
handoff file here it describes one moment.

The guards and the brief in sections 2 to 4 are **tool agnostic** and survive
whichever tool is in use. Only section 1 changes.

---

## 1. Which tool, and the two that did not work

**Status 2026-08-15 night: three match page variants are on the canvas**,
built under the Court Under Lights north star recorded in `DESIGN.md`:
`Match Page Broadcast Rail` (evolution), `Match Page Under the Lights` (full
bleed immersion, the owner's lean), and `Match Page V3 Stage and Rail` (V2's
stage bounded left, an honest analytics rail right: real rally durations,
real bounce map with off-table counted not clamped, one measured and one
gated claim card). All three carry real database rows. Open: the owner's
pick, then the port under the guards below.

**Status 2026-08-15 evening: the evidence pass ran and landed.** Two frames
live on the canvas in "My First Project", `Evidence Page Current` and
`Evidence Page Material`, both fed the real 58 `eval_runs` rows. The owner
approved the material frame and it is ported into `components/ui/card.tsx` and
`globals.css`; the guards below were applied and held. What remains for the
tool is the match page redesign and the sweep of the remaining hand built
panels.

**Chosen 2026-08-15: MagicPath, through the `magicpath-ai` CLI.**

Installed as an agent skill:

```bash
npx skills add https://github.com/magicpathai/agent-skills --skill magicpath
```

It lands in `.agents/skills/magicpath`, symlinked for Claude Code, and declares
`allowed-tools: Bash(npx -y magicpath-ai *)`, so it constrains itself to one
command family. Authentication is `npx -y magicpath-ai login`, a browser flow the
user has to run. Confirmed working 2026-08-15, CLI v2.6.1.

**Why it fits this repo better than the alternatives.** Its canvas template is
**Tailwind v4, CSS first, `@theme inline` in `index.css`, and no
`tailwind.config.js`**, which is exactly this project's setup. The portability
worry that shaped the earlier brief, that generated code would assume Tailwind v3
plus a `shadcn init` this repo does not have, mostly disappears.

**The direction that matters is the less obvious one.** `add` and `inspect` pull
prebuilt components from their registry into `src/components/magicpath/`, which
is probably not useful here because these surfaces are domain specific. What is
useful is **bringing this repository's UI onto their canvas**, restyling it where
it can be seen, and bringing it back; the skill documents that flow under
"Bring an existing repository into MagicPath" and
`references/using-magicpath-designs-in-local-code.md`.

**Two risks to hold.**

  - The install reported **Socket: 1 alert** and **Snyk: Med Risk**, and the
    installer's own closing line is "review skills before use; they run with full
    agent permissions". The skill was read before use. Its mitigations are the
    `allowed-tools` constraint and that everything runs through a published npm
    CLI rather than arbitrary scripts. That is better than nothing and it is not
    a clean bill of health.
  - **`add` installs npm dependencies.** Run `add --dry-run` and show the user
    what it wants before anything lands in `package.json`.

**Open Design was abandoned 2026-08-15.** Recorded so nobody re-derives it. The
source build needs Node `~24` against this machine's v26.7.0 and a pnpm that is
not installed. The desktop installer, `open-design-0.19.2-win-x64-setup.exe`, is
**completely unsigned**, `Get-AuthenticodeSignature` returns `NotSigned`, so
Windows SmartScreen blocks it with no publisher identity to attach reputation
to. Its SHA256 was verified byte identical to the official GitHub release for
tag `open-design-v0.19.2`, so the download was genuine, but the owner could not
get it installed and found poor reviews of the product. One durable fact from
it: **Open Design drives a coding agent rather than being driven by one**, so it
could never have appeared as a callable tool in a session.

**Claude Design was examined and set aside.** `/design-sync` is explicit
invocation only and its tooling is a **sync** surface: it pushes a local
component library up to a claude.ai design system project and reads it back. It
is a good home for `components/ui/` and a good gallery to judge the primitives
in, but nothing in it generates a visual direction. `list_projects` returned
empty, so nothing exists there yet.

---

## 2. The guards

Three, and the first is the one that matters most.

### Guard 1: it must read `CLAUDE.md` before it writes anything

`CLAUDE.md` at the repository root is the operating contract. Hard rule 2 bans
shot quality scores, technique efficiency, player similarity, matchup
recommendations, win probability, form ratings and any composite index, **by
name**. A design tool asked for a sports analytics dashboard will produce every
one of those unprompted, because that is what the training data for "sports
analytics dashboard" contains.

Put `CLAUDE.md` in its context explicitly. Do not rely on it discovering the file.

### Guard 2: three paths are off limits

```
frontend/src/components/Claim.tsx     the only component that renders a measured number
frontend/src/lib/claim.ts             hard rule 1, expressed so the compiler checks it
frontend/src/components/charts/       ChartFrame takes n as a required prop
```

**Their logic is the product. Only their classNames may change.** `claim.ts` is a
three member union with nowhere to put a bare rate, which is what makes it
impossible for a card to display an unmeasured number. A tool that "simplifies"
that union to make a card easier to style has removed the thing the project is
for.

### Guard 3: extend `app/globals.css`, do not install a second design system

It advertises 152+ design systems. This repo has a token layer already, added at
the start of this design pass: surface, line and ink roles, one accent, a three
value radius scale, and an elevation scale, all defined once in
`frontend/src/app/globals.css` under `@theme inline` and re-pointed by `.dark`.

There is **no `tailwind.config.js`** and **no `components.json`**, deliberately.
Tailwind v4 here is CSS first. Do not let it run a `shadcn init`, and do not let
it add a second palette beside the tokens. If it wants a colour, it should add a
role to the existing block.

**A test enforces part of this.** `frontend/src/lib/palette.test.ts` reads
`globals.css`, parses the hex values, recomputes every contrast ratio written in
the comments, and fails if a colour moved without its number moving. A design
change that drops a text role below 4.5:1 fails there rather than shipping.

---

## 3. After it runs, before you keep anything

In this order.

```bash
cd C:\dev\tt-platform
git status                    # what did it touch, and was any of it off limits
git diff -- frontend/src/components/Claim.tsx frontend/src/lib/claim.ts frontend/src/components/charts/
```

That diff should contain classNames and nothing else. Any change to a type, a
prop, a branch or a format function is the change being wrong rather than the
test being inconvenient.

```bash
cd frontend && npm test       # the claim formatter, the card, the palette
cd ../backend && .venv\Scripts\python.exe -m pytest -q
```

**If a claim test fails during a styling change, the change is wrong.** That is
the guard for the entire pass and it does not have exceptions.

Then read the rendered page for the four things a metric card owes: the value,
`n` written as `93 / 200`, the interval, and the interval method label. And check
that the median offset still reads **`+12.0 frames`**. A card that renders it as
`1200%` is the single worst failure available here, and it is what happens the
moment something assumes every `eval_runs` row is a proportion.

---

## 4. The brief

Copy from the line below.

---

**Product.** A table tennis broadcast analysis platform for coaches and analysts.
Ball trajectories, 3D reconstruction, rally structure, bounce placement. The
differentiator is not feature count: it is that **every number on screen carries
the denominator it was computed over**, and anything not yet measurable says so
rather than being hidden.

**Look.** Dark by default, cinematic, high production value. The footage is the
hero. This should feel like a professional analysis instrument that a broadcast
team would use, not a generic admin dashboard and not a restrained data tool. Use
depth, motion and a committed accent colour. Numbers should feel authoritative.

**Stack, which already exists and must be extended rather than replaced.**
Next.js 16 App Router, React 19, TypeScript, Tailwind v4 **CSS first with
`@theme inline` in `app/globals.css` and no `tailwind.config.js`**, Radix
primitives, `cva` + `clsx` + `tailwind-merge`, lucide icons, next-themes with the
class strategy, Recharts, three.js via `@react-three/fiber`, framer-motion. All
installed. There is no `components.json`, so do not run a `shadcn init`.

**A token layer and a primitive layer already exist. Build on them.**
`app/globals.css` defines surface, line, ink, accent, caution and alarm roles,
a three value radius scale and an elevation scale. `components/ui/` holds the
primitives every surface is built from. Adding a role to that block is right.
Adding a second palette beside it is not.

**What to design, in priority order.**

1. **The match page**, `/dashboard/matches/[id]`. This is the main attraction and
   the weakest page today. Full bleed video as the hero, a **ball tracking
   overlay drawn on the footage**, bounce markers, a live readout strip that
   updates with playback, and a rally timeline beneath. There are 80,936 real
   per frame ball positions driving the overlay, and the component that draws
   them already exists.
2. **The evidence page**, `/dashboard/evidence`. Every number in the system with
   its denominator and interval. The hard part: make a **gated** card, one that
   says "0 of 150 labels", look deliberate and premium rather than like an empty
   state. If gated cards look like the best thing on the page, the product's
   whole argument lands.
3. **The analytics page**, distributions and a bounce heatmap drawn on a table
   shaped grid.
4. **The shell**: nav, elevation model, dark ground.

**The card contract. Every metric card has four slots and they are never
optional:** the value, `n` written as `93 / 200`, the confidence interval, and
the interval method label. Design three visually distinct states:

```
  measured      a real number, e.g. 46.5%  ·  93 / 200  ·  39.7% to 53.4%
                ·  95% Wilson
  gated         no value at all. Shows "0 of 150 labels" and a one line reason.
                This is a first class state, not an error.
  unvalidated   a value with no ground truth behind it. Amber. Must not look
                like the gated state.
```

**Real numbers to design against, so nothing is invented:**

```
  rally boundary recall        0.465   93 / 200    [0.397, 0.534]  95% Wilson
  rally boundary precision     0.195   93 / 476    [0.162, 0.233]  95% Wilson
  median boundary offset       +12.0 frames  n = 93  [8, 15]  order statistic
  bounce placement accuracy    GATED   0 of 150 labels
  stroke side accuracy         GATED   0 of 200 labels
  ball detection rate          0.879   1305 / 1485  [0.861, 0.894]  95% Wilson
                               (measured 2026-08-15; this line said GATED 0 of
                               500 until then)
  242 rallies · 136 bounces on the table, 31 excluded off table
  4 matches · 45 jobs, 5 failed · 6.19 hours of wall clock
```

**Note the median is in FRAMES, not a percentage.** A card that renders +12.0 as
1200% is the single worst failure available here.

**Off limits. Do not edit the logic in any of these, only their classNames:**
`components/Claim.tsx`, `lib/claim.ts`, `components/charts/`.

**Banned, absolutely.** Do not invent or display: shot quality scores, technique
efficiency, player similarity, matchup recommendations, win probability, form
ratings, or any composite index. Do not display any rate without its
denominator. Do not fill empty space with plausible looking metrics. If a panel
has no data, design the empty state rather than inventing content for it.

**The specific gap, measured against a reference rather than described.** The
comparable product is `github.com/scrappydevs/ProVision`. Its token discipline is
worse than this repo's: it declares `--radius: 0.5rem` and then hardcodes 12px,
14px and 9999px throughout. What it has that this repo does not is **material**,
and the difference is layers per surface. Its `.glass-shot-card` carries seven,
against two here:

```
  translucent background      rgba(26,25,27,0.55)      we use an opaque fill
  backdrop blur               blur(14px) saturate(150%)  we have none
  inset specular              inset 0 1px 0 rgba(255,255,255,0.02)
  inner accent glow           inset 0 0 14px -6px rgba(155,123,91,0.04)
  drop shadow                 0 6px 24px rgba(0,0,0,0.35)   we have one
  top sheen, ::before         linear-gradient over the top 50%
  gradient border, ::after    padding 0.5px + mask-composite: xor
```

Four techniques worth taking, none of which touch what a card claims:

  - **Hairline borders at 0.5px**, not 1px. Sub pixel edges read as precision.
  - **A gradient border rather than a flat colour**, via a `::after` with
    `padding: 0.5px` and `mask-composite: xor`. One trick, most of the effect.
  - **Tint every border, shadow and highlight with the accent at low alpha**
    rather than with neutral grey, so the whole surface reads as one material.
  - **Ambient light sources**: a large blurred radial gradient parked off a
    panel corner makes a surface look lit rather than filled.

Anything using `backdrop-filter` needs `transform: translateZ(0)` and
`backface-visibility: hidden` beside it or it janks.

**Adding these belongs in the `Card` variants in `components/ui/card.tsx`, not
at call sites.** That is what the primitive layer is for, and it is why the
primitives were built before this brief was handed over.

**Also true and worth designing around:** there are no player names in this
corpus, so the players page is legitimately empty and needs an empty state that
reads as deliberate. 22.6 percent of reconstructed 3D points fall below the floor
and the trajectory viewer draws them rather than hiding them, so it needs a
visual language for "this is wrong and we are showing you".
