# Open Design: setup, guards, and the brief

Written 2026-08-14, at the start of the design pass. Delete it when the pass
closes; like every handoff file in this repo it describes one moment.

Two things live here. The first half is how to get the tool running on this
machine. The second half is what to tell it, and what it must not touch.

**Read the guards before the first run, not after.** It writes into this
repository directly. That is the whole reason it was chosen over a cloud mockup
tool, and it is also the entire risk.

---

## 1. What it actually is

From its own site, fetched 2026-08-14: an Apache-2.0, local first workspace that
"turns the coding agent you already run into a design engine", where "the minimum
is a local daemon plus an agent". BYOK, so it talks to your provider directly and
has no server of its own.

**The direction of control is the part worth being clear about.** Open Design
drives a coding agent. A coding agent does not drive Open Design. When you run
it, it opens its own agent session against this repo. That session is not the one
you are reading now, it does not inherit this conversation, and the only context
it gets is what you point it at. Section 3 is that pointing.

It also installs an MCP server into Claude Code, `od mcp install claude`, which
is the one path that runs the other way round. Nothing in this document depends
on that.

---

## 2. Setup

**Preconditions, measured on this machine 2026-08-14 rather than assumed:**

| Requirement | They ask for | This machine has |
|---|---|---|
| Node | `~24`, and Node 22 is called out as unsupported | **v26.7.0** |
| pnpm | `10.33.x` | **absent** |
| corepack | used to enable pnpm | **absent** |
| git | any | 2.55.0.windows.3 |

Two of those need action and one is a question.

**Node 26 is newer than the pin, not older.** A `~24` pin usually means 24.x
exactly, so 26 may be refused by an engines check or may work fine. Try it as is.
If the install refuses, install Node 24 beside it with `nvm-windows` rather than
downgrading the system Node, because `frontend/` builds against what is there now
and this repo should not be the thing that moves.

**`od` is already taken on this machine.** Their README warns that `/usr/bin/od`
can win on PATH, and here it does: in Git Bash, `type -a od` returns
`/usr/bin/od` three times over, which is the octal dump utility and not their
CLI. So call their binary by an explicit path, or use the config snippet their UI
offers, rather than typing a bare `od`. A bare `od mcp install claude` on this
machine will hand your arguments to a hex dumper.

**Install.** Their quickstart and their README disagree slightly on the run
command, so both are recorded rather than one being picked:

```bash
git clone https://github.com/nexu-io/open-design
cd open-design
corepack enable && pnpm install     # or: npm i -g pnpm@10.33.2 && pnpm install
pnpm tools-dev run web              # README
pnpm tools-dev                      # quickstart
```

Healthy output looks like a daemon and a web listener coming up together. The
quickstart names `http://127.0.0.1:17456` for the daemon and
`http://127.0.0.1:17573` for the UI, while the README says "development ports are
allocated dynamically unless you pass explicit port flags", so **read the ports
off your own terminal rather than off this page**.

Note what is already listening here before you start, so a port clash is
recognisable rather than mysterious: `3000` is `next dev`, `8000` is the backend
uvicorn.

**Point it at this repo:** `C:\dev\tt-platform`. Their docs describe cloning
their own repository as the happy path and say little about attaching an existing
project, so this is the step most likely to need improvisation. If it will only
work inside its own workspace, have it write into a scratch directory and port
the result across by hand rather than loosening any guard below to fit its
defaults.

---

## 3. The guards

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

## 4. After it runs, before you keep anything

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

## 5. The brief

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
  ball detection rate          GATED   0 of 500 labels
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

**Also true and worth designing around:** there are no player names in this
corpus, so the players page is legitimately empty and needs an empty state that
reads as deliberate. 22.6 percent of reconstructed 3D points fall below the floor
and the trajectory viewer draws them rather than hiding them, so it needs a
visual language for "this is wrong and we are showing you".
