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
change signal, recorded before this ran. What the ceiling is made of, and how
much of it a better boundary definition could ever recover, is decomposed in
"What the false positives are made of" below.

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

**Those medians are censored, and the correction matters.** A matched offset only
exists inside the tolerance, so the ±30 window clips the distribution and pulls
the conditional median toward zero. Pairing the same boundaries at a 250 frame
window, which censors nothing, gives the **uncensored** displacement:

| Kind | Censored median, matched pairs | Uncensored median, nearest production |
|---|---|---|
| start | -18.0 (n=33) | **-31.0** (n=93) |
| end | +15.0 (n=60) | **+19.0** (n=93) |

Reproducible from `scripts/annotation_agreement.py`.

**A correction to what this section first claimed.** When the start protocol was
settled on 2026-08-13 the failure mode being guarded against was named as *"a
median near -18 at 50 fps, the flight time of a legal toss"*, and this document
first put the matched start offsets of -18, -16 and -22.5 next to it and called
it consistency. **That leaned on the censored statistic.** Uncensored the start
displacement is -31 frames, not -18, so the agreement with a toss flight time is
materially weaker than first written and is withdrawn as a reading. What survives
is the direction and the fact of a systematic displacement, not its size matching
a particular physical event.

**The end result is stronger than first written, and is now measured directly
rather than inferred.** This document originally reasoned transitively: our ends
sit 15 frames before TTHQ's, the segmenter's sit 15 frames after ours, therefore
the segmenter is near TTHQ. Comparing the two directly, on footage neither our
protocol nor our labeling can influence, gives **+2.0 frames** pooled, and +2 on
both 01 and 10. See the three way comparison below.

**And there is a prediction on record that the uncensored number fails.** On
2026-08-13, while the start protocol was being settled, this project measured the
segmenter's starts as running early by **a median 17.5 frames against TTHQ's
strike based `Begin`**, and wrote that labeling at the strike "produces an offset
near 17.5". That measurement was made on the **head clips**, which are rally
segmentation's development set and the exact frames Phase 3 was forbidden to
label. Past them the same quantity is **31 frames**, measured directly against
TTHQ on footage outside the heads.

**So the start displacement roughly doubles off the development set.** 17.5
frames on the footage the segmenter's thresholds were chosen on, about 31 past
it. That is what a development set does, and it is the reason
`src/api/services/labeling.py` refuses to let a label be written inside one. The
comparison is thin on the evaluation side, n=11, and the two measurements use
different footage by construction, so this is a gap worth recording rather than a
figure worth quoting.

**What this is not.** Nothing here shows the segmenter has any notion of a toss
or of the ball going dead. Its four vetoes are about ball motion, and at 31
frames the start displacement is not the flight time of a toss anyway. The claim
is the weaker one: **the boundary offsets are systematic and in opposite
directions at the two ends of a rally**, and on ends the segmenter agrees with an
independent human annotation.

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

### 1a. Is the labeler the outlier or is the segmenter? Three annotations, compared pairwise

Added 2026-08-14 after the run, in response to the right question: a
displacement between two annotations says nothing on its own about which of them
moved. Three annotations of the same footage exist and only one is a model, so
the question is answerable. `scripts/annotation_agreement.py`, 250 frame window
so nothing is censored, medians in frames.

**Starts. The labeler is not the outlier.**

| | 01 | 03 | 10 | pooled |
|---|---|---|---|---|
| **TTHQ minus ours** | -0.5 (n=4) | **0.0** (n=5) | 0.0 (n=3) | **0.0** (n=12), range -3 to 1 |
| segmenter minus ours | -27 | -33 | -16 | -31 (n=93) |
| **segmenter minus TTHQ** | -33.5 | -49.5 \* | -15 | **-31** (n=11) |

Our starts agree with an independent annotation team at a median of **0.0
frames** on every source, including 03, where our five starts land at median 0.0,
range -1 to 0, and where start recall against the segmenter is 1 of 40. The third
row is the one our protocol cannot influence: **the segmenter is displaced from
TTHQ by the same amount it is displaced from us**, -31 against -31. Two humans
working independently agree to within a frame and the model differs from both.

**Ends. Our protocol is the outlier, by the design decision that made it one.**

| | 01 | 03 | 10 | pooled |
|---|---|---|---|---|
| TTHQ minus ours | +14 | +8 | +18 | **+15** (n=12) |
| segmenter minus ours | +20 | +16 | +18 | +19 (n=93) |
| **segmenter minus TTHQ** | **+2** | +27 \* | **+2** | **+2** (n=11) |

TTHQ and the segmenter agree with each other to **within 2 frames** on the two
sources where the comparison is clean, and both sit about 15 frames after ours.
Our protocol marks an end at the last contact with a racket or the table; TTHQ
marks where the ball goes dead; the segmenter closes when motion stops. The
latter two converge and ours is earlier than both.

**So end recall of 0.600 is suppressed by a protocol choice rather than by model
error.** That choice was deliberate, recorded in advance, and is not a defect,
but it is now measured rather than assumed, and it means the end half of this
measurement is closer to "does the segmenter use our definition" than to "does
the segmenter find the end".

\* **03's third row is not readable.** A 250 frame window pairs boundaries across
03's merged spans, and its ranges run past ±150. Read 01 and 10 there. Every cell
whose range exceeds 100 frames is flagged in the script's own output for this
reason.

**The n is small and no interval is quoted.** Twelve starts and twelve ends, in
per source cells of 3 to 5. This is enough to say the labeling is not
idiosyncratic and not enough to bound it. No `eval_runs` row is written and none
should be, for the same reason the Phase 3 agreement check wrote none: 24
boundaries is far below the seeded gate of 100.

### 2. Source 01's camera cut: not supported, and a finding this document first got wrong

On 2026-08-13 the labeler recorded that **video 01 cuts from a close up to the
wide angle at the moment the serve is struck**, which is the exact frame the
start protocol names, and predicted that 01's starts would be worse than 03's.
Recorded before anything was run, which is why it was worth more than saying it
afterwards.

**This section first reported the prediction as confirmed with the sign
reversed. That was wrong, and the error was censoring again.** Matched start
offsets put 01 at +12 frames against -16 to -22.5 everywhere else, which read as
01 being displaced about 30 frames and being the only source displaced at all.
Matched offsets exist only inside ±30, and 01's uncensored displacement sits near
that edge, so the surviving pairs are a right hand slice of its distribution and
their median is not its median.

**Uncensored, 01 is unremarkable.** Every labeled start against its nearest
produced start, 250 frame window:

| Source | n | Median | In seconds | Inside the ±window |
|---|---|---|---|---|
| 10 | 7 | -16 | -0.32 s | 7 of 7 |
| **01** | 22 | **-27** | **-0.54 s** | 14 of 22 |
| 301 | 23 | -37 | -0.74 s | 10 of 23 |
| 301@1200-1800 | 8 | -46 | -0.92 s | 1 of 8 |
| 03 | 40 | -33 | **-1.10 s** | 1 of 40 |

**Every source is displaced in the same direction and 01 has the second smallest
displacement of the five.** There is no 01 specific anomaly in the starts, so the
prediction is neither confirmed nor refuted by this measurement: 01 is ordinary
among five sources.

**And the mechanism the prediction proposed is separately not supported.** It
said the labeler cannot see the strike through the cut and therefore marks late.
TTHQ annotated four starts on 01 and they sit at a median **-0.5 frames** from
ours, range -2 to 1. On the evidence available, 01's labels are not late. Four
boundaries is thin, and it is the only independent evidence there is.

**The prediction as stated is untestable regardless.** It compares 01 against 03
and 03 contributed one matched start out of 40.

**What was right about it.** 01 does have the widest matched start spread of any
source, -30 to 23, the full width of the window. The camera cut may well make 01
harder; nothing here shows it moved 01's starts in either direction.

**The lesson, since it cost two findings in one document.** A statistic
conditioned on matching is conditioned on the tolerance, and at these
displacements the tolerance is doing most of the conditioning. Both this finding
and the toss flight time reading above were artifacts of reading a censored
median as if it were the distribution's. Any future comparison of offsets across
strata has to use the uncensored pairing, which is what
`scripts/annotation_agreement.py` exists to make cheap.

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

## What the false positives are made of

Added 2026-08-14 in answer to the obvious question: precision is 0.195, so is
that the segmenter being wrong or the boundary definition not matching? Both, in
a proportion that is exactly computable. Reproducible from
`python scripts/run_phase4.py --dry-run`.

### The identity

Every produced boundary that matched nothing is one of exactly two things.

```
476  produced boundaries
200  labeled boundaries
     ----------------------------------------------------
276    surplus by count, no labeled counterpart to match
107    labeled boundaries missed on placement
     ----------------------------------------------------
383    false positives
```

`surplus + placement = false positives`, always, because
`(produced - labeled) + (labeled - matched) = produced - matched`. It is an
identity rather than a measurement, and it is here because the two terms have
different remedies and only one is about where a boundary sits.

| | n | Precision | 95 percent Wilson |
|---|---|---|---|
| achieved | 93 / 476 | **0.1954** | 0.1623 to 0.2334 |
| ceiling, if every labeled boundary matched | 200 / 476 | **0.4202** | 0.3766 to 0.4650 |

**So a perfect boundary definition is worth at most 2.15x, and lands at 0.420.**
That is the whole headroom available to placement work, redefinition, offset
correction or any combination of them. **72 percent of the false positives, the
276, cannot be recovered by any of it**, because there is no labeled boundary for
them to match.

**`surplus` is signed and video 03 is negative**, 70 produced against 80 labeled.
Its failure is merging rather than invention, so the ceiling does not bind there
and it is the one source of five that behaves the opposite way to the others.

### Where the false positives sit

Attribution by span overlap, deliberately looser than the matching tolerance,
because the question is what footage the segmenter fired on rather than whether
it hit a boundary.

| The span containing the false positive overlaps | n | Share |
|---|---|---|
| a labeled rally | 93 | 24.3 % |
| a labeled replay | 34 | 8.9 % |
| **neither** | **256** | **66.8 %** |

**128 of 238 produced spans, 53.8 percent, overlap no labeled rally and no
labeled replay**, covering 8,321 frames. A human watched that footage and marked
nothing in it.

The 34 here and the 12 in the replay attribution above answer different
questions and neither is wrong: 12 is "within tolerance of a labeled replay
**boundary**, one to one", the strict test that mirrors the matching rule, and 34
is "the **span** overlaps a labeled replay at all". Neither changes precision.

### The check that makes those false positives real

The reading above only holds if the labeling is complete. If the labeler had
missed rallies inside the examined extents, productions there would be counted as
false positives for a reason that says nothing about the segmenter, and this
whole section would be measuring the labeling instead.

| Source | Extent | Labeled | Produced | Labeled spans | Produced spans | Ratio |
|---|---|---|---|---|---|---|
| 01 | 22,150 | 11.2 % | 27.1 % | 22 | 58 | 2.64x |
| 03 | 8,130 | 26.0 % | 62.0 % | 40 | 35 | **0.88x** |
| 10 | 8,700 | 13.2 % | 24.4 % | 7 | 16 | 2.29x |
| 301 | 30,001 | 8.0 % | 34.9 % | 23 | 92 | 4.00x |
| 301@1200-1800 | 9,972 | 9.5 % | 33.0 % | 8 | 37 | 4.62x |
| **total** | **78,953** | **11.5 %** | **34.1 %** | **100** | **238** | |

**Labeled rallies cover 11.5 percent of the examined footage, and rallies were
measured at 10.7 percent of broadcast footage on 2026-08-11**, independently,
while the Phase 2 footage budget was being decided and long before any of this
existed. The labeled share lands within a point of a number from outside this
measurement. Had the labeler missed a large share of rallies it would sit well
below it.

**The segmenter claims 34.1 percent, three times reality.** The per source ratio
separates the two failure modes cleanly: four sources over produce by 2.29x to
4.62x, and **03 alone under produces at 0.88x** because it merges. That is why no
single fix moves both pooled numbers much. A shot change signal attacks over
production, which is real on four sources and absent on the fifth, and the fifth
is the one carrying 40 percent of the label set and the worst recall.

The 10.7 percent constant lives in `src/eval/phase4.py` as
`RALLY_SHARE_OF_BROADCAST` with a test pinning it, so the completeness check
lands near an external number rather than being compared against itself.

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
recorded as expected before this ran.

**And that refutes a prediction the spec made in advance.** Spec section 16 says
replay marks exist so that Phase 4 can report "precision and precision excluding
replays, both with denominators", and expected replays to be **"the largest
single cause of false positives"**, reasoning from replays being 7.6 percent of
annotated frames against 7.5 percent for rallies. Measured:

| | Numerator over denominator | Point | 95 percent Wilson |
|---|---|---|---|
| precision, as published | 93 / 476 | 0.1954 | 0.1623 to 0.2334 |
| precision, excluding replays | 93 / 464 | **0.2004** | 0.1665 to 0.2392 |

**Replays are 12 of 383 false positives, 3.1 percent, and removing them moves
precision by 0.005, well inside its own interval.** Frame share did not predict
false positive share. The over production is somewhere else: crowd shots, between
points footage and merged spans.

**One bound on that, stated because it limits the claim.** Only 20 replay spans
were labeled, so only **40** replay boundaries exist and a one to one assignment
can attribute at most 40 false positives to them. 12 of 383 is therefore a floor
on the true replay contribution, not a complete accounting, and it would rise if
the examined footage held replays the labeler did not mark.

**The second figure is reported here and deliberately not written to
`eval_runs`.** The spec asked for it in advance, which makes it a seeded metric
rather than a post hoc one, but `claim_gates` seeds no threshold for
`rally_boundary_precision_excluding_replays` and adding one now would be seeding
a gate after the number exists, which hard rule 3 forbids. Whether that metric
family should exist is a decision for whoever owns the exit conditions. Raised,
not taken.

---

## Tests

`tests/test_harness.py` 40, `tests/test_median.py` 17, `tests/test_phase4.py` 42,
`tests/test_annotation_agreement.py` 13.

**Thirty eight mutants, every one caught.** Each guard was reverted in turn and the
matching test failed: the same kind clause, the source partition on both sides,
the inclusive tolerance edge, the one to one assignment, the nearest first
ordering, the tie break, both unmatched populations reaching their denominators,
the pairing refusing a non alternating sequence, the rollup counting rallies that
matched nothing, the order statistic rank, the even n median, the extent rule on
both sides, the model only span filter, the replay exclusion, the frozen label
set precondition, the label inside extent check, the build once guard, the freeze
call, the single transaction, and the `generate_series` casts.

**Three of those mutants found real defects rather than confirming a fix.**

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
instant, and closing that gap is a decision rather than a fix.** Uncensored,
starts are opened a median **31 frames** early and ends closed **19** late
against a ±30 frame tolerance, and the three way comparison says the two halves
have different owners: on starts the segmenter disagrees with two humans who
agree with each other, and on ends our own protocol is the one that differs from
both TTHQ and the segmenter.
Three things could be done and none of them is available now: re-centring the
tolerance would turn a seeded threshold into a dial; restating the protocol would
need relabeling against a frozen set; seeding a second metric with an offset
correction is legitimate but has to be seeded before it is computed and before
anyone has seen what it would give, which is no longer true of anything in this
document. **This belongs to whoever owns the exit conditions, and it is raised
rather than acted on.**

**Precision is bounded by over production at 0.420** and will stay there until
the segmenter can tell a between points shot from live play. That needs a shot
change signal, which needs table keypoint detection, which is not built. **72
percent of the false positives are outside the reach of any boundary definition
change**, so the protocol question above and this one are separate problems with
separate remedies, and only this one has real headroom in it.

**And the shot change signal is not a general fix either.** Four sources over
produce by 2.29x to 4.62x and 03 under produces at 0.88x by merging, while 03
carries 40 percent of the label set and the worst recall. Whoever picks this up
should expect it to move precision and not recall, and should say so before
starting rather than after.

**Uplift's heights on real footage are still 5 to 72 cm out at annotated
contacts** and Phase 4 measured nothing about them. Rally boundaries were the
only labeled ground truth. It remains the largest open question and it is now the
largest one with no measurement attached.

**Video 03 carries 40 percent of the label set and returns the worst recall**, so
the pooled figure is weighted toward the source the segmenter handles worst. This
is a property of where the boundaries were labeled, not of the corpus, and it is
stated so that a reader does not take 0.465 as a per source expectation.

**Whether `rally_boundary_precision_excluding_replays` should be a metric.** The
spec asked for it in advance and it is computed above, 0.2004 against 0.1954, but
it is not in `eval_runs` because no gate was seeded for it. Adding the gate now
would be seeding a threshold after seeing the number. The decision belongs to
whoever owns the exit conditions, and the honest note beside it is that the
figure moves nothing: it sits inside the published interval.

**`MIN_SPAN_FRAMES` is now harder to change, not easier.** The spec records an
argument from physics for raising it from 10 toward 20, and says Phase 4's frozen
labels are the precondition for deciding it. The labels exist, but the evaluation
has now been computed and read, so any change to that parameter would be fitted
to a measurement somebody has seen. Anyone raising it has to state in advance
what they expect it to do, and restate or withdraw every figure computed under
the old value.
