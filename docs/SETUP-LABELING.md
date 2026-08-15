# Running the labeling tool

Phase 3's surface: a FastAPI backend and a Next.js page at `/dashboard/label`.

**The other nine surfaces in spec section 9 were built in Phase 5 on
2026-08-14** and are reached from the same dev servers this document starts.
Nothing below changes; the labeling tool is unchanged and its set is still
frozen.

Read `docs/SETUP-GUIDE.md` first for the database and corpus setup this assumes.

**The Phase 3 rally boundary set is frozen** as of 2026-08-14T00:51:14Z, holding
200 boundaries. Nothing below can add to it or remove from it, and a second set
is not a way around that: the frozen one is what the harness measures against.
This document remains the guide to running the tool, which is what the next
label target, bounces or stroke side, would use.

**Two traps in reading progress**, both hit during the Phase 3 session. The
progress bar shows a `claim_gates` `min_n` of 100, which is not the 200 boundary
phase target, so it reads "100 of 100" at the halfway point. And the sidebar's
`total labels` counts replay marks, which deliberately cannot move the gate, so
it reaches 200 while the boundary count is lower. The number that matters is the
one beside the bar.

**If a fix does not appear to take, check the server before the code.** `uvicorn`
without `--reload` serves whatever it loaded at start, and a stale process cost
real time here.

---

## 1. Configuration

`backend/.env` needs, beyond what SETUP-GUIDE already lists:

    SUPABASE_URL=https://<project-ref>.supabase.co

That is the only new backend variable. **There is no JWT secret to configure.**
This project's Supabase signs access tokens asymmetrically, ES256, and publishes
the public half at `/auth/v1/.well-known/jwks.json`, which the API fetches. The
API therefore holds no key that can mint a token.

`frontend/.env.local`, copied from `frontend/.env.example`:

    NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
    NEXT_PUBLIC_SUPABASE_ANON_KEY=<anon or publishable key>
    NEXT_PUBLIC_API_URL=http://localhost:8000

Both come from Supabase Settings, API. **Use the anon or publishable key.** The
service_role key bypasses row level security entirely and must never appear in
anything prefixed `NEXT_PUBLIC_`. The anon key is safe in a browser bundle
because it grants nothing on its own: RLS is what decides.

---

## 2. Footage

Three steps, in order. None of them are quick and none are repeated often.

**Activate the venv first.** Every command below is `python`, which means
`backend/.venv`, not whatever `python` is on PATH. Running them against the
system interpreter fails at the first import with
`ModuleNotFoundError: No module named 'psycopg'`, which reads like a missing
dependency rather than the wrong interpreter.

    # PowerShell, which is what this project is developed on
    cd C:\dev\tt-platform\backend
    .\.venv\Scripts\Activate.ps1

    # bash
    cd backend && source .venv/Scripts/activate

Or skip activation and call the interpreter directly, which is what a script
should do:

    .\.venv\Scripts\python.exe fetch.py --verify

Then:

    cd backend

    # The manifest sections.
    python fetch.py --only 01,03,10,301

    # Footage past those sections. Download each source once, whole, then cut
    # ranges from the local copy. Asking the server for a range does not work
    # reliably: --download-sections is remuxed by ffmpeg over one HTTPS
    # connection with no fragment retry, and five of six ten minute range
    # requests failed all three attempts on 2026-08-12. Without that flag
    # yt-dlp uses its own fragmented downloader, where --retries works.
    python fetch.py --only 10,301,01 --whole

    # These now cut locally, because the archives above exist. No network.
    python fetch.py --only 10  --range 00:05:00-00:15:00
    python fetch.py --only 10  --range 00:15:00-00:25:00
    python fetch.py --only 10  --range 00:25:00-00:35:00
    python fetch.py --only 301 --range 00:10:00-00:20:00
    python fetch.py --only 301 --range 00:20:00-00:30:00
    python fetch.py --only 01  --range 00:10:00-end

    # Check what landed, and write videos rows.
    python fetch.py --only 01,03,10,301 --verify --register

    # The copies the browser is served.
    python scripts/prepare_labeling_media.py --all-fetched

**`--verify` is worth running even though `fetch.py` now checks itself.** The
self check compares the frame count against what was requested, which catches a
truncated download; `--verify` also compares resolution and frame rate against
the manifest, which catches a format that quietly changed.

**A range fetch is a separate video.** `--range 00:10:00-end` on entry 01 writes
`01_r600-end.mp4` and registers `source_ref = 01@600-end`, because its frame 0 is
not video 01's frame 0. It carries a `.fetch.json` sidecar recording the range.

---

## 3. Run it

Two processes.

    cd backend
    uvicorn src.api.app:app --reload --port 8000

    cd frontend
    npm run dev

Then open `http://localhost:3000/dashboard/label` and sign in. The sign-in is a
magic link, so the address has to be one you can read mail at.

Sign in **before** expecting to see videos: `videos` is filtered by RLS to rows
whose `created_by` is you, and `--register` writes them with whatever profile
ran it.

---

## 4. Labeling

No mouse in the hot path. Spec section 8.

| Key | Does |
|---|---|
| `J` / `L` | shuttle back / forward. Tap again to go faster: 1x, 2x, 4x, 8x |
| `space` | play and pause at 1x |
| `esc` | stop |
| `,` / `.` | step one frame back / forward |
| `shift` + `,`/`.` | ten frames |
| `left` / `right` | jump 5 seconds |
| `shift` + arrow | jump 30 seconds |
| `[` / `]` | jump to the previous / next mark |
| `S` / `E` | choose start or end |
| `K` | mark a boundary at the current frame |
| `A` | flag the next mark ambiguous |
| `R` | mark a replay span rather than a rally |
| `N` | mark a service let |
| `U` | undo the last mark |

After a mark the tool flips start to end and back, because a start is almost
always followed by an end.

**The shuttle stops at 8x because the browser does.** Measured in Chromium on a
1080p50 labeling copy, requested against effective: 1x gives 1.0, 2x gives 2.0,
4x gives 4.0, 8x gives 7.3, and 16x gives only 8.1. Past 8x the number in the
corner would be a claim about nothing. Crossing a source faster than that is what
the arrow keys are for, because a seek costs the same whatever the distance.

**Your own marks appear as ticks on the timeline** and `[` and `]` jump between
them. They are your labels, not model output: hard rule 6 is about predictions
anchoring you, and your own previous decision is what append-only labeling is
for.

**Where to mark.** Decided 2026-08-13 and fixed for the life of a set.

**START is the racket contact that serves the ball into play**: the first frame
in which the ball has left the bat. This matches TTHQ's own `Begin`, measured at
a median of 7 frames before the first bounce.

ITTF Law 2.5.1 puts the ball in play earlier, at the toss release, about 18
frames sooner at 50 fps. That is deliberately not used, for two reasons. The
segmenter fires at the toss, so labeling there would produce a Phase 4 boundary
offset near zero and no reader could tell a calibrated segmenter from a
definition chosen to look calibrated. And the strike is the crisper frame: at
release the ball separates gradually, about 3 cm in the first frame, while at
the strike it goes from stationary to 15 to 25 m/s between one frame and the
next. See PROJECT-STATE.

**END is the frame of the last contact the ball makes with a racket or with the
table, whichever is later.** Into the net ends at the racket contact that sent it
there. Hit long ends at that racket contact. A point won on the table ends at the
final bounce. The ball reaching the floor afterwards is not part of the rally.

**A service let is a rally.** The ball was in play, it is the main camera, the
calibration is right, and the segmenter firing there is correct behaviour rather
than a false positive, so leaving it unmarked would penalise it for being right.
ITTF puts the ball in play until the rally is decided as a let or a point, so a
let is a completed rally that scored nothing and the replayed point is a second
rally. Mark both, pressing `N` on the let.

A let still counts toward the 200 target, unlike a replay. The flag exists only
so Phase 5 can keep a one second non-point out of a rally length distribution
without losing the fact that it happened.

Measured over TTHQ's 27 annotated spans: none has a `Netz` within 15 frames of
its start and none lacks a receiver hit, so **TTHQ does not annotate lets as
rallies**. This project does, for the reason above.

**Mistakes can be removed while the set is open.** `U` undoes the last mark, and
each mark in the list has a small cross. Spec section 8 says "append-only", and
this reads that as immutable once frozen: the sentence that follows it is
"Freezing a set makes it immutable", which would be redundant otherwise. A
labeler who cannot remove a mis-keyed mark has to leave a boundary they know is
wrong in the set, and it would reach Phase 4 as ground truth. **After freezing,
nothing can be removed**, which is the protection that actually matters.

**A boundary is one event.** A rally contributes two, so 200 boundaries is about
100 rallies. Hard rule 10.

**Replays are not rallies, and are marked as replays.** A slow motion replay is
the same point again from a different camera. There is one calibration per video,
fitted to the main camera, so a replay's bounce coordinates would be projected
through the wrong homography entirely; it would also double count the point and
put a slow motion duration into the rally length distribution.

Press `R` and mark the replay's start and end anyway. A replay mark **never
counts toward the 200 target** and cannot move a gate. It exists so Phase 4 can
say which of the segmenter's false positives fell inside a replay, which matters
because the segmenter has no shot change signal and cannot tell them apart:
measured on video 10's head, 3 of the 15 spans it produced fall inside annotated
replays, and speed was measured as a discriminator and does not separate them.

Measured over the annotated footage, replays are **7.6 percent of frames against
7.5 percent for rallies**: only about one rally in three is replayed, but slow
motion means each replay fills as many frames as the point did. Without the
marks, Phase 4 would report one precision figure with its largest single cause
invisible.

**Ambiguity is logged, never resolved.** If a boundary genuinely cannot be placed
within a few frames, mark it and press `A` rather than guessing. A guess that
later reads as ground truth is worse than a flagged uncertainty.

**Model predictions are not shown, and cannot be.** Hard rule 6: seeing output
anchors a labeler and inflates accuracy. This is enforced by the API having
nowhere to put a prediction rather than by the UI choosing not to draw one.

**Frames before the first labelable one are refused by the API**, not merely
discouraged. Videos 01, 03 and 10 start at frames 7,851, 871 and 6,301, because
everything before those is the head clip rally segmentation's thresholds were
chosen on. Entry 301 and every range fetch start at 0.

---

## 5. Freezing

Freezing is permanent and is the precondition for the evaluation harness. An open
set cannot be measured against, and a frozen one cannot be added to. The API
refuses to freeze an empty set, because freezing is permanent and an empty frozen
set can never be filled.

---

## 6. TTHQ's own boundaries

    python scripts/load_tthq_boundaries.py --dry-run

24 of TTHQ's 58 `Begin` and `End` events on the clean sources sit past the head
clips. Loaded with `origin = 'external'` and a citation, they are an **agreement
check on the labeler** over frames where both exist, which is otherwise the only
independent check on the labeling there is.

They are not the ground truth. 24 against a seeded gate of 100 is not close, and
TTHQ's annotator had their own definition of where a rally starts. A
disagreement is a question, not a defect.
