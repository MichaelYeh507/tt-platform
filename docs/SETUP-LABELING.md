# Running the labeling tool

Phase 3's surface: a FastAPI backend and a Next.js page at `/dashboard/label`.
Everything else in spec section 9 is Phase 5 and is not built.

Read `docs/SETUP-GUIDE.md` first for the database and corpus setup this assumes.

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
| `J` / `L` | back / forward one frame |
| `shift` + `J`/`L` | ten frames |
| `alt` + `J`/`L` | fifty frames |
| `space` | play and pause |
| `S` / `E` | choose start or end |
| `K` | mark a boundary at the current frame |
| `A` | flag the next mark ambiguous |

After a mark the tool flips start to end and back, because a start is almost
always followed by an end.

**A boundary is one event.** A rally contributes two, so 200 boundaries is about
100 rallies. Hard rule 10.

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
