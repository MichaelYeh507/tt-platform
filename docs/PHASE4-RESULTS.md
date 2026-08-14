# Phase 4 Results: Measurement

The first rates this project has produced. Written 2026-08-14 on machine **M1**
(`RTX 4060 Laptop GPU, 8188 MiB, Windows 11`), against the main Supabase project
in `us-east-1`.

Before this run, `eval_runs` held zero rows and no rate existed anywhere in the
project. It now holds 54, and everything in this document is read back from
them.

Spec section 13's exit condition: *three numbers exist in `eval_runs` with
intervals.* **Met.** Recall, precision and a median boundary offset, pooled and
across ten strata each, every one carrying its denominator and an interval.

---

## The three numbers

Pooled, over the frozen 200 boundary set and the five examined extents.

| Metric | Value | 95 percent interval | Numerator over denominator | Method |
|---|---|---|---|---|
| `rally_boundary_recall` | **0.465** | 0.397 to 0.534 | 93 / 200 | Wilson |
| `rally_boundary_precision` | **0.195** | 0.162 to 0.233 | 93 / 476 | Wilson |
| `rally_boundary_median_offset_frames` | **+12.0** | 8 to 15 | n = 93 | order statistic |

Both seeded gates ask for `min_n = 100` and both denominators clear it: 200
labeled boundaries and 476 produced ones. The gates were read, not chosen, and
neither was touched.

**The offset is signed, produced minus labeled**, so a positive number means the
segmenter's boundary is later than the human's. It exists only for the 93 pairs
that matched, so it is censored at the tolerance by construction: no offset
beyond 30 frames can appear at 50 fps, or 18 at 30 fps. It describes the
boundaries that matched and says nothing about the 107 that did not.

**Read the two rates together, because they are not independent.** Precision is
recall times 200 over 476. With 476 productions against 200 labels and a one to
one assignment, precision cannot exceed 200/476 = **0.420** whatever the
segmenter does with placement, so 0.195 is 46.5 percent of a ceiling that over
production sets. That ceiling is a fact about the segmenter having no shot
change signal, recorded before this ran.

---

## How they were computed

**The tolerance was seeded on 2026-08-13**, while `eval_runs` was empty and
`src/eval/harness.py` did not exist. A produced boundary matches a labeled one
when all three hold: same kind, within **0.6 s**, assignment one to one and
nearest pair first. 0.6 s is 30 frames on the four 50 fps sources and 18 on
video 03, which is the one 30 fps source. Nothing about the value was revisited
and no result was seen before it was fixed.

**The frame set is the five examined extents**, frozen at
`2026-08-14T20:14:07Z` as `Phase 4 rally boundaries, five examined extents`,
**78,953 frames**, digest `e3a56baa...9b33`. Both endpoints included.

| Source | Extent | Frames | fps | Tolerance |
|---|---|---|---|---|
| 01 | 7,851 to 30,000 | 22,150 | 50 | 30 |
| 03 | 871 to 9,000 | 8,130 | 30 | 18 |
| 10 | 6,301 to 15,000 | 8,700 | 50 | 30 |
| 301 | 0 to 30,000 | 30,001 | 50 | 30 |
| 301@1200-1800 | 0 to 9,971 | 9,972 | 50 | 30 |

**The digest agrees between two independent implementations.** `frame_set_digest`
in migration 0001 and `digest_of` in `src/eval/frame_set.py` were both applied to
this membership and produced the same hex. This is the first set large enough for
an ordering or collation difference between them to have shown, and none did.

**`301@1200-1800` stops at its last mark and that is not neutral.** Labeling
stopped there when the 200th boundary was reached, so 20,028 frames of it were
never examined. Ending an extent at the last mark excludes exactly the footage
where the segmenter might have fired unchecked, so it can only **help**
precision. It is used because it is what the labeler reports happened. The other
four extents run to the end of their labelable range.

**What counted as produced.** A `rallies` row with `source = 'model'` contributes
two boundaries, and a boundary counts when its own frame is inside the extent.
238 spans qualified, giving 476 boundaries. **Four spans were excluded**, all on
video 10, all from Phase 2a jobs on 2026-08-12 that ran inside the development
head Phase 3 was forbidden to label. The extent rule removed them, rather than a
date filter that would have to be maintained.

**Replay marks reach neither denominator.** The frozen set holds 240 labels: 200
rally boundaries and 40 replay marks. A replay is not a rally, so the 40 are out
of both rates, which is what `PROJECT-STATE.md` fixed on 2026-08-13.

**The seeded rule cost nothing on this data.** Greedy nearest first made 93
pairs; a maximum cardinality assignment under the same tolerance also makes 93.
The two were computed separately so the run could say this rather than assume it.
Likewise **no miss was caused by contention**: of the 107 labeled boundaries that
matched nothing, zero had a same kind production within tolerance that had gone
to another label.

---

## Per source and per kind

Hard rule 10: a start and its end share failure modes, so 200 boundaries are not
200 independent draws and the pooled interval overstates the evidence. Every
stratum below is a **view of one assignment**, never a re-run, so the counts sum
to the pooled counts.

### Recall

| Stratum | Recall | Interval | n |
|---|---|---|---|
| pooled | 0.465 | 0.397 to 0.534 | 93 / 200 |
| kind = start | **0.330** | 0.246 to 0.427 | 33 / 100 |
| kind = end | **0.600** | 0.502 to 0.691 | 60 / 100 |
| source = 10 | 0.929 | 0.685 to 0.987 | 13 / 14 |
| source = 01 | 0.705 | 0.558 to 0.818 | 31 / 44 |
| source = 301 | 0.500 | 0.361 to 0.639 | 23 / 46 |
| source = 301@1200-1800 | 0.312 | 0.142 to 0.556 | 5 / 16 |
| source = 03 | 0.263 | 0.179 to 0.368 | 21 / 80 |

Every per source denominator is below the seeded gate of 100, which is the gate
doing its job: none of these five is publishable on its own and the pooled figure
is.

### Precision

| Stratum | Precision | Interval | n |
|---|---|---|---|
| pooled | 0.195 | 0.162 to 0.233 | 93 / 476 |
| kind = end | 0.252 | 0.201 to 0.311 | 60 / 238 |
| kind = start | 0.139 | 0.101 to 0.188 | 33 / 238 |
| source = 10 | 0.406 | 0.255 to 0.577 | 13 / 32 |
| source = 03 | 0.300 | 0.205 to 0.415 | 21 / 70 |
| source = 01 | 0.267 | 0.195 to 0.354 | 31 / 116 |
| source = 301 | 0.125 | 0.085 to 0.181 | 23 / 184 |
| source = 301@1200-1800 | 0.068 | 0.029 to 0.149 | 5 / 74 |

### Per rally

| Stratum | Both boundaries found | One | Neither | Rallies |
|---|---|---|---|---|
| pooled | 23 | 47 | 30 | 100 |
| 01 | 11 | 9 | 2 | 22 |
| 10 | 6 | 1 | 0 | 7 |
| 301 | 5 | 13 | 5 | 23 |
| 301@1200-1800 | 1 | 3 | 4 | 8 |
| 03 | **0** | 21 | 19 | 40 |

**23 of 100 rallies had both boundaries found and 47 had exactly one.** A pooled
recall of 0.465 over 200 draws implies a tighter interval than the evidence
supports, and this is the row that shows why: the failures are correlated inside
a rally, and on video 03 not one of the 40 rallies got both.

---

## What the misses are, which is the more useful half

A recall says how many were found. It does not say whether a miss was a rally the
segmenter never saw or a boundary it found and placed differently, and those mean
opposite things.

Of the **107 labeled boundaries that matched nothing**:

| | Count |
|---|---|
| a production within tolerance went to another label | **0** |
| nearest same kind production within twice the tolerance | 63 |
| nearest same kind production beyond that | 44 |
| no same kind production anywhere in that source | 0 |

Nearest distance across the 107: minimum **19 frames**, median **45**, maximum
329. The minimum is on video 03, whose tolerance is 18, so at least one miss is
a single frame outside.

**Almost none of these is a rally the segmenter did not see.** 36 of 03's 40
labeled rallies, 21 of 301's 23, and 7 of 301@1200-1800's 8 lie **wholly inside**
a produced span. The segmenter is finding the rallies and disagreeing about where
they begin and end.

---

## The two structural findings

### 1. Starts are opened early and ends are closed late, and both offsets match a definitional gap recorded in advance

Matched pairs, per kind:

| Kind | n | Median offset | Interval | Range |
|---|---|---|---|---|
| start | 33 | **-18.0 frames** | -22 to 7 | -30 to 23 |
| end | 60 | **+15.0 frames** | 12 to 16 | -16 to 26 |

And the misses point the same way. For the 67 unmatched **starts**, the nearest
production is earlier than the label on every source, at a median of -37 frames
on 01, -33 on 03, -44 on 301 and -47 on 301@1200-1800.

Two numbers already in `PROJECT-STATE.md`, both written before this ran, sit
exactly on top of these.

**The start.** The protocol marks a start at the racket contact that serves the
ball into play. When that choice was settled on 2026-08-13, the failure mode
being guarded against was named as *"a median near -18 at 50 fps, the flight
time of a legal toss"*. The matched start offsets on the sources other than 01
are -18, -16 and -22.5. The segmenter opens its span about a toss earlier than
the protocol's start.

**The end.** The TTHQ agreement check found our ends sitting a median **15 frames
earlier** than TTHQ's, and read that as TTHQ marking where the ball goes dead
while this project marks the last contact. The segmenter's ends sit a median
**+15 frames** later than ours, with an interval of 12 to 16. The segmenter is
landing on TTHQ's convention, on 60 pairs, having been told about neither.

**What this is not.** Nothing here shows the segmenter triggers on the toss
specifically, or that it has any notion of the ball going dead. Two quantities
agreeing to within a frame or two is consistency, not mechanism, and the
segmenter's four vetoes are about ball motion rather than about either event. The
claim is the weaker one: **the boundary offsets are the size of the definitional
gap between "the ball is in flight" and "the racket makes contact", in both
directions**, and that gap was measured and written down before this run.

**The consequence for how recall is read.** With a start distribution centred at
-18 against a tolerance of 30, a large share of starts falls outside by
definition rather than by failure, which is why start recall is 0.330 against
0.600 for ends. **This measurement is a joint test of two things**: whether the
segmenter finds the rally, and whether it agrees with the protocol about which
instant the rally begins. It cannot separate them, and 0.465 should not be read
as the first alone.

**Nothing was changed in response and nothing could be.** Re-centring the
tolerance on the observed offset would be turning the seeded threshold into the
dial hard rule 3 exists to prevent, and the label set is frozen so the protocol
cannot be restated against the same evidence. See the open item at the end.

### 2. Source 01's starts are displaced 30 frames from every other source, and the direction is the opposite of the one predicted

On 2026-08-13 the labeler recorded that **video 01 cuts from a close up to the
wide angle at the moment the serve is struck**, which is the exact frame the
start protocol names, and predicted that 01's starts would be worse than 03's.
Recorded before anything was run, which is why it is worth more than saying it
afterwards.

Matched start offsets, per source:

| Source | n | Median | In ms | Range |
|---|---|---|---|---|
| **01** | 14 | **+12.0** | +240 | -30 to 23 |
| 03 | 1 | -18.0 | -600 | |
| 10 | 7 | -16.0 | -320 | -22 to 7 |
| 301 | 10 | -22.5 | -450 | -30 to 14 |
| 301@1200-1800 | 1 | -22.0 | -440 | |

**01 is displaced about 30 frames from every other source, and it is the only
source displaced at all.** The prediction named the right source and the right
boundary kind.

**It got the sign wrong, and the sign is informative.** The mechanism proposed
was that the labeler cannot see the strike through the cut and marks the first
frame after it, so 01's labels are late; late labels make produced minus labeled
**more negative**. The observed displacement is **more positive**. The reading
that fits the sign is the same camera cut acting on the other side of the
pipeline: the detector cannot track the ball through the close up, so the
segmenter's span cannot open until after the cut, and the **production** is late
rather than the label.

Nothing here distinguishes the two with certainty, since separating them needs
ground truth on the true contact frame and there is none. What can be said is
that only one of the two candidate mechanisms has the observed sign.

**And the prediction as stated cannot be tested.** It compares 01 against 03, and
03 contributed **one** matched start out of 40. There is no 03 start distribution
to compare against.

**The source flagged as suspect has the second best start recall**, 0.636 against
1.000 on video 10 and 0.025 on 03, because the late production and the early
opening partly cancel on 01 and do not cancel anywhere else. A source can be
harder to label and score better, and this is what that looks like.

### 3. Video 03 is where recall goes, and the cause is span length rather than detection

03 holds 80 of the 200 boundaries, 40 percent of the set, and returns the lowest
recall at 0.263 with **zero** rallies matched on both boundaries.

| Source | Labeled rallies | Median labeled length | Produced spans | Median produced length | Extent covered, labeled | Extent covered, produced |
|---|---|---|---|---|---|---|
| 01 | 22 | 116 fr | 58 | 101 fr | 11.2 % | 27.1 % |
| **03** | **40** | **41 fr** | 35 | **107 fr** | 26.0 % | 62.0 % |
| 10 | 7 | 129 fr | 16 | 112 fr | 13.2 % | 24.4 % |
| 301 | 23 | 82 fr | 92 | 104 fr | 8.0 % | 34.9 % |
| 301@1200-1800 | 8 | 120 fr | 37 | 36 fr | 9.5 % | 33.0 % |

03's rallies are the shortest in the corpus at a median 41 frames, and its
produced spans are the longest relative to them at 107. **The segmenter merges**:
26 of its 35 spans contain exactly one whole labeled rally, three contain two,
and one contains four, so 36 of 40 labeled rallies sit wholly inside a
production. It covers 62 percent of the extent against 26 percent labeled.

This is the source `PROJECT-STATE.md` already describes as the one whose between
points footage is *the table with the ball on it*: there is nothing for a motion
based veto to close a span on. 03 also carries the tightest tolerance in the
corpus, 18 frames rather than 30, because 0.6 s at 30 fps is fewer frames. Both
push the same way.

---

## What is in `eval_runs`

54 rows: three metrics across the pooled view, five sources, two kinds, and the
ten source by kind cells. Every row names the frozen label set and the frozen
frame set, and every row carries `config` with the tolerance, the extents, the
assignment rule and the date the tolerance was seeded.

**One row family is not a proportion and does not claim to be.** The median
offset rows carry `ci_method = 'order_statistic'`, a distribution free interval
from the binomial order statistics, `numerator` null because a median is not a
count of successes, `denominator` the number of matched pairs, and
`config.unit = 'frames'`. Wilson is the interval for a proportion and writing
`'wilson'` beside a median would have been a lie in a column. Spec section 11
asks for this number beside the other two; `claim_gates` seeds no threshold for
it, and none was added, because seeding a gate after the number exists is what
hard rule 3 forbids.

**`eligible_n` is null on every row, including precision's, and that is a
decision rather than an omission.** Precision's denominator does move with the
model, which is the hazard `eligible_n` exists for, but there is no fixed count
of candidate boundaries to put there: a segmenter producing fewer spans shrinks
its own denominator and nothing in boundary units bounds it. What is fixed is the
footage, and that is pinned by `frame_set_id`, which is frozen and digested
rather than merely recorded. Writing 78,953 into `eligible_n` would compare
boundaries against frames through the `denominator_within_eligible` check and
read as though the two were one unit. The point is recorded in each precision
row's config as `denominator_is_model_chosen`.

**False positive attribution, which moves nothing.** Of the 383 unmatched
productions, **12** sit within tolerance of a labeled replay boundary. A replay is
not a rally, so they stay false positives and precision is unchanged. The count
is here because the 40 replay marks were collected for exactly this attribution,
and because a segmenter with no shot change signal firing inside replays was
recorded as expected before this ran. 12 of 383 is a small part of the over
production; most of it is elsewhere.

---

## Tests

`tests/test_harness.py` 40, `tests/test_median.py` 17, `tests/test_phase4.py` 31.

**Twenty six mutants, every one caught.** Each guard was reverted in turn and the
matching test failed: the same kind clause, the source partition on both sides,
the inclusive tolerance edge, the one to one assignment, the nearest first
ordering, the tie break, both unmatched populations reaching their denominators,
the pairing refusing a non alternating sequence, the rollup counting rallies that
matched nothing, the order statistic rank, the even n median, the extent rule on
both sides, the model only span filter, the replay exclusion, the frozen label
set precondition, the label inside extent check, the build once guard, the freeze
call, the single transaction, and the `generate_series` casts.

**Two of those mutants found real defects rather than confirming a fix.**

**A guard that could never fire.** `_candidate_pairs` checked that two boundaries
shared a source, and deleting that check broke no test, because `match_boundaries`
already partitions by source before calling it. The cross source test was passing
on the partition, not on the guard. The dead check was removed and the mutation
moved onto the partition, which the test does catch. A dead guard is worse than
no guard, because a reader stops looking for the live one.

**A tie break nothing exercised.** The determinism test shuffled its inputs 25
times and passed with the tie break deleted, because its fixture had no tie that
decided anything. Two tests were added with real ties: two labels exactly 30
frames from one production, and two productions exactly 30 frames either side of
one label, the second of which decides whether that boundary contributes -30 or
+30 to the published median.

**And a defect the database tests caught before the run reached main.** The frame
set insert used `generate_series(%s, %s)`, and psycopg sends a small Python int
as `int2`, for which `generate_series` has no overload. Postgres raised
`AmbiguousFunction`. Every frame number in this project fits in a smallint, so it
would have failed on every input rather than on an unlucky one, and nothing short
of executing the statement would have found it. This is the fourth instance in
three days of the one defect class this suite is structurally unable to see:
nothing executed the thing.

---

## Open, going into Phase 5

**The measurement cannot separate finding a rally from agreeing about its
instant, and closing that gap is a decision rather than a fix.** Starts are
opened a median 18 frames early and ends closed 15 late, both the size of a
definitional gap recorded in advance, and both eat into a ±30 frame tolerance.
Three things could be done and none of them is available now: re-centring the
tolerance would turn a seeded threshold into a dial; restating the protocol would
need relabeling against a frozen set; seeding a second metric with an offset
correction is legitimate but has to be seeded before it is computed and before
anyone has seen what it would give, which is no longer true of anything in this
document. **This belongs to whoever owns the exit conditions, and it is raised
rather than acted on.**

**Precision is bounded by over production at 0.420** and will stay there until
the segmenter can tell a replay and a between points shot from live play. That
needs a shot change signal, which needs table keypoint detection, which is not
built. This is the same missing signal behind the replay finding, the one
calibration per video finding, and 01's camera cut.

**Uplift's heights on real footage are still 5 to 72 cm out at annotated
contacts** and Phase 4 measured nothing about them. Rally boundaries were the
only labeled ground truth. It remains the largest open question and it is now the
largest one with no measurement attached.

**Video 03 carries 40 percent of the label set and returns the worst recall**, so
the pooled figure is weighted toward the source the segmenter handles worst. This
is a property of where the boundaries were labeled, not of the corpus, and it is
stated so that a reader does not take 0.465 as a per source expectation.
