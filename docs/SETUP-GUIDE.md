# Setup Guide

Companion to `TT-PLATFORM-SPEC.md`. Follow in order. Step 0 is a gate: if it
fails, stop and do not build anything else.

---

## Step 0: Go/no-go (do this first, ~1 hour)

Three checks. All three must pass before any scaffold exists. Two of them are
outside your control, which is exactly why they go first.

### 0.0 Prerequisites that bite on Windows

Three of these were missing on a clean Windows 11 machine and each one blocks a
later step with an error that does not name the real cause. Install them first.

| Missing | Symptom | Fix |
|---|---|---|
| ffmpeg | `ffmpeg: command not found`, and yt-dlp cannot merge or cut | `winget install --id Gyan.FFmpeg -e` |
| x64 VC++ runtime | `import torch` raises `OSError WinError 126` loading `c10.dll` | `winget install --id Microsoft.VCRedist.2015+.x64 -e` |
| CA bundle for urllib | `CERTIFICATE_VERIFY_FAILED` when torch.hub downloads weights | `pip install certifi`, then set `SSL_CERT_FILE` |

**ffmpeg does not reach `PATH` until the shell restarts.** Either open a new
shell after installing or call it by absolute path. winget puts it under
`%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\ffmpeg-*-full_build\bin`.

**The VC++ runtime is a machine-wide Microsoft package, not a python
dependency.** torch installs cleanly without it and only fails at import. Verify
with `vcruntime140.dll`, `vcruntime140_1.dll`, `msvcp140.dll` and `concrt140.dll`
in `C:\Windows\System32`. torch's own error message names this correctly.

**The CA bundle failure is not a dead link.** Check with
`curl -o /dev/null -w "%{ssl_verify_result}\n" <url>` before assuming the host is
gone. Python's `urllib` does not use pip's certificates, and on a fresh install
its default verify path points at `C:\Program Files\Common Files\SSL/cert.pem`,
which does not exist. Do not work around this by disabling verification:

```bash
pip install certifi
export SSL_CERT_FILE=$(python -c "import certifi; print(certifi.where())")
```

### 0.1 Hardware

```bash
nvidia-smi          # note GPU model and VRAM
python3 --version   # need 3.12.x
node --version      # need 20+
ffmpeg -version
```

Record the GPU model. It becomes the `hardware` field on every job row and the
denominator of the deployment-cost claim. No GPU means CPU inference, which is
slow but not disqualifying; it changes the cost number from interesting to
merely honest.

### 0.2 torch.hub loads without mmcv

```bash
mkdir -p ~/tt-probe && cd ~/tt-probe
python3 -m venv .venv && source .venv/bin/activate
pip install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 \
  --index-url https://download.pytorch.org/whl/cu124
pip install opencv-python numpy
```

`--index-url`, not `--extra-index-url`. With `--extra-index-url` pip also sees
PyPI, where the Windows wheel for `torch==2.6.0` is CPU only, and it may install
that instead. The failure is silent: the import works and `cuda.is_available()`
returns False. Check the suffix after installing, it must read `2.6.0+cu124`.

There is no cu125 wheel. A driver reporting CUDA 12.5 takes the cu124 build.

Then read the **ball detection tutorial** in `github.com/KieDani/UpliftingTableTennis`
and load `segformerpp_b0` exactly as documented there. Do not trust a hub
signature from memory, including mine. Load the smallest variant first; if b0
works, b2 is a config change.

**Timebox this to 3 hours.** If the install fights you, that failure is a
legitimate writeup and the project ends there. Never `pip install mmcv`.

### 0.3 TTHQ videos still fetchable

Open `video_list.txt` in the repo. Pick three entries, try to fetch them, and
follow the repo's ffmpeg processing instructions.

```bash
pip install yt-dlp
# attempt the three entries per the repo's documented method
```

YouTube-sourced datasets rot. If a meaningful share of the list is dead, the
evaluation corpus is gone and the reproduction number with it. Find out now.

**Record which entries resolve.** That list becomes your corpus manifest.

> Gate: overlay renders on one clip, and enough of `video_list.txt` resolves to
> assemble a test split. Proceed only if both hold.

---

## Step 1: Accounts (~20 min)

| Service | Tier | What you need from it |
|---|---|---|
| **Supabase** | Free | Project URL, anon key, service role key, a Postgres `DATABASE_URL` |
| **GitHub** | Free | Public repo |
| **Vercel** | Hobby | Connect to the repo later, in Phase 5 |

**Corrected 2026-08-11: create two projects, both in the region nearest this
machine.** One main, one scratch, because the test fixture drops and recreates
the public schema. Region is not a detail. Measured here, from a machine in US
East: 76.6 ms median round trip to a us-west-2 project against 15.2 ms to
us-east-1, and 540 ms against 362 ms to open a connection. `jobs.wall_clock_s`
includes every round trip a handler makes, so a badly placed database puts
geography inside a latency number and there is no way to subtract it afterwards.
Both projects were moved to us-east-1 for this reason. `jobs.db_region` now
records the answer in the row.

Nothing else. No RunPod, no Redis, no Docker registry, no error tracking. The
backend runs on your machine for the entire build; that is the claim, not a
limitation.

**Supabase free tier pauses after 7 days idle.** That is what killed the RAG
project's database. Touch it weekly or accept re-provisioning.

---

## Step 2: Repo scaffold (~30 min)

```bash
mkdir tt-platform && cd tt-platform && git init
```

```
tt-platform/
├── .github/workflows/test.yml
├── .gitignore
├── README.md
├── CLAUDE.md
├── docs/
│   ├── TT-PLATFORM-SPEC.md
│   └── ENGINEERING-STANDARDS.md
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── migrations/
│   │   └── 0001_init.sql
│   ├── scripts/
│   │   └── fetch.py
│   ├── src/
│   │   ├── api/
│   │   │   ├── main.py
│   │   │   ├── db.py
│   │   │   ├── routes/
│   │   │   └── services/
│   │   ├── engines/      # torch.hub wrappers, swappable by config
│   │   ├── worker/       # job claim loop
│   │   └── eval/         # wilson.py, harness.py
│   └── tests/
└── frontend/
    ├── .env.example
    └── src/
```

### `.gitignore` (root)

```gitignore
# secrets
.env
.env.local
*.pem

# data layer: never commit media, frames, or weights
data/
*.mp4
*.mov
*.mkv
frames/
checkpoints/
*.pt
*.pth
outputs/

# python
.venv/
__pycache__/
*.egg-info/
.pytest_cache/

# node
node_modules/
.next/
```

Commit this **before** the first file that could touch data. A secret in git
history is a rewrite; a secret never committed is nothing.

---

## Step 3: Supabase (~40 min)

The migrations were written in Phase 1 and are committed. This step applies them;
nothing here has to be composed from the spec any more.

1. Create a project. Region close to you. Save the database password.
2. Apply the migrations, in order, in the SQL editor or through the CLI:

```bash
npm install -g supabase
supabase init
supabase link --project-ref <ref>
supabase db push
```

| File | What it does |
|---|---|
| `0000_local_auth_shim.sql` | **Skip this against Supabase.** It fakes `auth.users`, `auth.uid()` and the three roles so the same migrations apply to a bare local Postgres. Running it against Supabase would replace a real identity function with one that trusts an unsigned session variable |
| `0001_init.sql` | The full schema: subjects, media, frame sets, jobs and the claim loop, pipeline output, measurement tables, and the seeded `claim_gates` |
| `0002_rls.sql` | Row level security and the grants it depends on |
| `0003_compute_percentiles.sql` | `compute_n`, `compute_p50_ms`, `compute_p95_ms` and `compute_max_ms` on `jobs`, with the five constraints that keep a distribution from being written without its denominator. **Not optional:** `runner.finish()` writes these columns on every job and raises `UndefinedColumn` without them |
| `0004_coordinate_frame_comments.sql` | Column comments stating the table centred coordinate frame. Metadata only |
| `0005_detection_confidence_comments.sql` | Column comments on `detections.visible` and `detections.confidence`, recording that the detector's own visibility flag is true for every input. Metadata only |
| `0006_poses.sql` | Per frame, per person player poses, written by the `pose` job kind. Keyed by `job_id` so re-runs coexist |
| `0007_match_players.sql` | Which players a match's source title names, as a join table with `title_side`. Written by `scripts/link_players.py` |
| `0008_player_portraits.sql` | Portrait citation columns on `players`: a portrait is a cited document's own image, hotlinked by the browser and never stored |
| `0009_portrait_sources.sql` | Generalises the portrait citation from a video to any source document and adds the direct image URL column |

**Apply them by name and never by globbing the directory.** A glob picks up
`0000_local_auth_shim.sql`, which must never reach Supabase.
`backend/tests/test_migrations.py` pins the list as an exact tuple, so adding a
migration means editing that assertion, which is the moment anyone would notice
`0000` appearing.

2b. **Optional: the match and player derivation chain.** Four scripts turn raw
   `videos` rows into named matches and players. All four are optional: every
   surface that reads their output degrades to a designed empty state when the
   data is absent, so skipping this leaves the dashboard working with matches
   titled by manifest key and an empty players page. They need `videos` rows,
   so run them after `fetch.py` (Step 5), in this order:

```bash
python scripts/link_matches.py          # one matches row per broadcast; --plan previews
python scripts/derive_match_titles.py   # verbatim source titles and player names, via YouTube oEmbed
python scripts/link_players.py          # match_players links parsed from the stored titles; --dry-run previews
python scripts/set_player_portraits.py  # portrait candidates; the owner confirms faces before they render as confirmed
```

   Each is idempotent and each writes only what its source document states:
   titles verbatim, player names as spelled, no dates, no near/far sides, no
   invented fixtures. `set_player_portraits.py` writes candidates only;
   confirmation (`--confirm-all`) is a human decision after checking faces
   against footage.

3. Confirm it applied:

```sql
select count(*) from claim_gates;                   -- 5, seeded
select count(*) from pg_policies where schemaname = 'public';
```

**What the policies say.** Owners read and write the rows they created; pipeline
output is reached through the video it came from. `eval_runs`, `claim_gates`,
`frame_sets` and `frame_set_members` have a `select` policy and **no write policy
at all**. With RLS enabled, a command with no permissive policy is denied, so
nothing holding a browser session can write a number. The harness runs under the
service role, which bypasses RLS. That absence is the mechanism, not an
oversight, and `backend/tests/test_migrations.py` fails if a write policy is ever
added to one of those four tables.

4. Keys: Settings then API. Three values.
   - `anon` key, frontend, safe in the browser bundle
   - `service_role` key, backend only, **never** in anything `NEXT_PUBLIC_`
   - A Postgres `DATABASE_URL`, the worker, for `FOR UPDATE SKIP LOCKED`. The
     pooled REST endpoint will not do: row locking is a database feature
     PostgREST does not expose

   **Corrected 2026-08-11: use the session pooler, not the direct connection.**
   This item said "direct `DATABASE_URL`" and the reasoning above it is still
   correct, so it stays. What changed is availability: `db.<ref>.supabase.co`
   **does not resolve at all** from here, for either project created on this
   date, which is current Supabase behaviour without the IPv4 add-on. The
   original text was not wrong about REST versus Postgres, it was wrong to
   assume the direct hostname exists.

   Take **Connect**, then **Session pooler**, port 5432. Percent encode the
   password: `@` is `%40`, `#` is `%23`, `$` is `%24`, `/` is `%2F`, `?` is
   `%3F`, `:` is `%3A`. Unencoded, libpq splits the userinfo on the first `@`
   and silently reads part of the password as the hostname, which fails as a DNS
   error rather than an authentication one. `tests/conftest.py` refuses any URL
   whose libpq and `urlsplit` readings disagree.

5. Optional, and worth it. Create a second, empty Supabase project or a local
   Postgres and put its connection string in `TEST_DATABASE_URL`. The schema and
   RLS tests then run; without it they skip. **It must be scratch:** the fixture
   drops and recreates the public schema, which is why it has its own variable
   rather than reusing `DATABASE_URL`.

   The separation is checked, not assumed. If `TEST_DATABASE_URL` resolves to the
   same database as `DATABASE_URL`, pytest stops during collection with an
   explanation and runs nothing. The comparison is on the Supabase project ref
   rather than the host, because two projects in one region share a session
   pooler hostname and are distinguished only by the username,
   `postgres.<project-ref>`.

```bash
cd backend
TEST_DATABASE_URL=postgresql://... python -m pytest tests/test_rls.py -q
```

6. **Use the session pooler, port 5432, not the transaction pooler on 6543.**
   Under transaction pooling a connection is handed back to the pool at every
   commit, so anything held at session scope is lost. Two things here need that.
   psycopg prepares statements automatically once a query repeats, and prepared
   statements are session state, so the worker's claim loop is exactly the
   workload that trips it. Session level advisory locks, if the worker ever takes
   one, have the same problem.

   `FOR UPDATE SKIP LOCKED` itself is **not** a reason. A row lock lives inside a
   transaction, and a transaction runs on one connection under either pooling
   mode, so the claim query is correct on both. What makes the long-running claim
   awkward under transaction pooling is that the job is processed while its
   transaction is open, which pins a pooled connection for the length of the job.
   That is a throughput argument, not a correctness one, and it is worth keeping
   the two apart: believing SKIP LOCKED needs session mode would also rule out
   the transaction pooler for the API, where it is the right choice.

---

## Step 4: Environment files

`backend/.env.example` (commit this; never commit `.env`):

```bash
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_SERVICE_ROLE_KEY=
DATABASE_URL=postgresql://postgres:[password]@db.xxxx.supabase.co:5432/postgres
MODEL_CACHE_DIR=./checkpoints
MODEL_NAME=segformerpp_b0
# Corrected 2026-08-11: this said RTX 4070 Laptop, 8GB. Phase 0 measured an
# RTX 4060 Laptop GPU with 8188 MiB, and backend/.env.example was already right.
HARDWARE_LABEL="RTX 4060 Laptop GPU, 8188 MiB, Windows 11"
DB_REGION=us-east-1
```

`frontend/.env.example`:

```bash
NEXT_PUBLIC_SUPABASE_URL=https://xxxx.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=
NEXT_PUBLIC_API_URL=http://localhost:8000
```

`HARDWARE_LABEL` is not decoration. It is stamped on every job row and it is
what makes the latency claim reportable.

---

## Step 5: Backend local (~30 min)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
# On Windows the activate script is elsewhere and the line above silently does
# nothing, leaving `python` pointing at the system interpreter. Every later
# command then fails at its first import with `No module named 'psycopg'`,
# which reads like a missing dependency rather than the wrong interpreter.
#   PowerShell:  .\.venv\Scripts\Activate.ps1
#   git bash:    source .venv/Scripts/activate

# Torch first, from the CUDA index only. See the note below.
pip install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 \
  --index-url https://download.pytorch.org/whl/cu124

# Everything else from PyPI, which is where these actually live.
pip install fastapi uvicorn "psycopg[binary]" pydantic-settings python-dotenv \
  opencv-python numpy scipy pandas pytest certifi yt-dlp pglast
pip freeze > requirements.txt
```

**Why this is two commands, not one.** Step 0.2 explains why torch must come
from `--index-url` rather than `--extra-index-url`: the extra form lets pip
prefer the CPU only Windows wheel from PyPI and installs a torch that never sees
the GPU. But `--index-url` restricts pip to that one index for the whole command,
and fastapi, uvicorn, psycopg and the rest are not published there, so a single
combined command fails to resolve them. Splitting the install is the fix. Verify
with `python -c "import torch; print(torch.__version__, torch.cuda.is_available())"`,
which must print a `+cu124` suffix and `True`.

`certifi` is in the second list because `torch.hub` downloads model weights over
HTTPS and Python on Windows may have no CA bundle to verify them with. See
`docs/PHASE0-RESULTS.md` for the failure this prevents.

Three of the others earn their place for a reason worth stating. `pandas` reads
the TTHQ annotation CSVs when the split is reconstructed. `yt-dlp` is what
`fetch.py` calls, and it needs **ffmpeg** on PATH or in `FFMPEG_DIR` to download
a section of a video rather than the whole thing. `pglast` embeds the real
Postgres and PL/pgSQL parsers, so `tests/test_migrations.py` catches a syntax
error in a trigger body without a database.

Two processes, run in separate terminals:

```bash
uvicorn src.api.main:app --reload --port 8000   # API
python -m src.worker.runner                      # job worker
```

The worker is separate on purpose. Inference takes minutes and must never block
a request thread.

---

## Step 6: Frontend local (~20 min)

```bash
npx create-next-app@latest frontend --typescript --tailwind --app --eslint
cd frontend
npm install @supabase/supabase-js @supabase/ssr recharts
npm run dev
```

Recharts covers the heatmap and distributions. Nothing else is needed for v0;
animation and theming are explicit non-goals.

---

## Step 7: CI (~10 min)

`.github/workflows/test.yml`:

```yaml
name: tests
on: [push, pull_request]
jobs:
  pytest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: '3.12' }
      - run: pip install -r backend/requirements-ci.txt
      - run: cd backend && pytest -q
```

Keep a `requirements-ci.txt` without torch. CI runs the logic tests (Wilson,
gating, homography, binning, state machine) and should not download a GPU stack.
That split is what keeps CI under a minute.

---

## Step 8: Remote

- **GitHub:** create the repo public. Fill in description and topics; those show
  in profile cards and are Part 3 checklist items.
- **Vercel:** wait until Phase 5. Connecting it now gives you a deploy of an
  empty dashboard.
- **Backend hosting:** not yet, and possibly never. Running locally is the claim.
  If you need it reachable for the demo, Railway or Render at ~$5/month, or a
  Cloudflare tunnel for free.

---

## Step 9: Verify before handing to Claude Code

```bash
# fresh clone into a clean directory, per Part 3
cd /tmp && git clone <your-repo> verify && cd verify
```

- [ ] `.gitignore` committed before any data touched the tree
- [ ] No `.env` in `git log --all --full-history -- '*.env'`
- [ ] Both `.env.example` files present
- [ ] `0001` through `0009` applied, `0000` not; tables visible in Supabase
- [ ] `pytest -q` runs (zero tests is fine at this point; the command must work)
- [ ] API starts, worker starts, frontend starts
- [ ] Step 0 gate passed and its results written into `docs/PHASE0-RESULTS.md`

That last one matters. Phase 0 produces your first real numbers (which model
loaded, how long it took, how many `video_list.txt` entries resolved). Write
them down when you have them, not later from memory.
