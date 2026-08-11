# CLAUDE.md

Handoff context for Claude Code on the table tennis broadcast analysis platform.
Read `docs/TT-PLATFORM-SPEC.md` and `docs/ENGINEERING-STANDARDS.md` before writing
code. This file is the operating contract, not a summary of them.

---

## What this project is

Coach and analyst facing analysis of table tennis broadcast footage. Ball
trajectories, 3D reconstruction, rally structure, bounce placement, stroke
classification, player comparison.

The differentiation is **not** feature count. It is that every claim carries a
denominator, gating happens in the database and the API rather than in a
notebook, and the labeling tool is a product surface.

---

## Hard rules

1. **No number without a denominator.** Any rate the API returns must come from
   an `eval_runs` row with `denominator` and a Wilson interval, or must be
   returned in the gated shape `{gated: true, have: n, need: m}`. There is no
   third option. A property test enforces this.

2. **Never invent a metric.** If a value has no ground truth to check it
   against, it does not ship. Specifically banned: shot quality scores,
   technique efficiency, player similarity, any composite index. These are model
   inference rendered as measurement and they are the exact failure this project
   exists to avoid.

3. **`claim_gates` thresholds are seeded before results are seen.** Never adjust
   a threshold after looking at a number. If a threshold seems wrong, say so and
   stop; do not edit it.

4. **Never commit video, frames, model weights, or `.env`.** Commit provenance
   (source refs, timestamps, frame ranges) and a fetch script.

5. **Contamination guard.** Any video with `in_tthq_split = 'train'` is excluded
   from evaluation. Enforced in code and asserted in a test.

6. **The labeling UI does not render model predictions while a label set is
   open.** Seeing predictions while labeling anchors the labeler and inflates
   accuracy. Freezing the set is a precondition for running the harness.

7. **No em dashes in prose**, in code comments, docs, or commit messages.

8. **Never echo a secret back.** Not a password, not a connection string, not an
   API key, in any form: plain, percent encoded, partially masked, or "for your
   records". This includes repeating a value the user just supplied, printing one
   in command output, and putting one in a summary. Write secrets to
   `backend/.env` and refer to them by variable name only. When a value must be
   transformed, do the transformation inside a script that reads and writes the
   file, and report only that it was done. If a check needs to prove something
   about a secret, print a property rather than the value: a length, a boolean,
   a hash prefix, or which characters need percent encoding.

8. **Do not write README results, resume bullets, or any specific number before
   the measurement exists.** Placeholder brackets in a document are a known
   failure mode here; do not create new ones.

---

## Stack

- Backend: FastAPI, Python 3.12, psycopg
- Worker: separate process, claims jobs via `FOR UPDATE SKIP LOCKED` on the
  `jobs` table. No Celery, no Redis.
- DB: Supabase Postgres, RLS on all user-owned tables
- Models: torch.hub, `segformerpp_b0` / `segformerpp_b2` / `wasb`. **Never
  ViTPose, never mmcv.**
- Frontend: Next.js App Router, TypeScript, Tailwind, Recharts
- Tests: pytest

---

## Layout

```
backend/src/api/routes/      HTTP surface
backend/src/api/services/    business logic
backend/src/engines/         torch.hub wrappers, swappable by config
backend/src/worker/          job claim loop
backend/src/eval/            wilson.py, harness.py
backend/tests/               pytest
frontend/src/app/dashboard/  routes per spec §9
```

---

## Phase order, and what "done" means

Do not start a phase before the previous exit condition holds.

| Phase | Exit condition |
|---|---|
| 0 unblock | Overlay renders on one clip; `video_list.txt` entries resolve |
| 1 foundation | `python fetch.py` rebuilds corpus from empty dir; a job runs end to end and writes rows |
| 2 pipeline | A video produces rallies, bounces in table coordinates, 3D trajectories |
| 3 labeling tool | 200 rally boundaries labeled at 150+/hr, set frozen |
| 4 measurement | Three numbers exist in `eval_runs` with intervals |
| 5 analytics + frontend | A stranger loads a match and sees gated analytics |
| 6 publish | Fresh clone by a stranger runs in five minutes |

**Phase 3 before Phase 5 is deliberate.** Labeling is the only irreplaceable
work. If asked to reorder so the frontend comes first, flag that the risk row
changes before doing it.

**Phase 4 is the checkpoint.** If the schedule collapses, stopping after Phase 4
leaves a defensible project. Stopping mid-Phase-5 leaves nothing.

---

## Test priorities

Write tests alongside the code that produces numbers, not afterward.

1. Wilson implementation against hand-computed values
2. Claim gating: no endpoint can emit a rate without a denominator
3. Homography and coordinate projection on a synthetic table
4. Heatmap binning; off-table bounces excluded, not clamped
5. Rally boundaries: no rally, one continuous rally, adjacent with no gap
6. Bounce detection on synthetic parabolas
7. Label set immutability after freeze
8. Contamination guard
9. Job state machine; crashed workers release claims
10. Stroke classifier including the facing-away left/right swap
11. Routes, auth, RLS

Target 60 to 80. `pytest -q` output goes in the README at Phase 6.

Do not write tests for the borrowed detector. That is what reproduction fidelity
measures.

---

## Attribution

Acknowledge in the README, at the top, not in a footnote:
- UpliftingTableTennis (Kienzle, Ludwig, Lorenz, Satoh, Lienhart, WACV 2026)
- TrackNet (yastrebksv)

Cite the paper. Never imply a downloaded detector was trained here.

---

## Things to raise rather than silently do

- A threshold in `claim_gates` looks wrong
- A metric is requested that has no ground truth
- The spec and the code disagree
- A phase exit condition cannot be met as written
- Anything that would put a number in a document before it is measured
