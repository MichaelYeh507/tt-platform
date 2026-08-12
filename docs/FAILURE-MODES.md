# Failure Modes: SegFormer++ B0 Ball Detection

Where the detector breaks, on the TTHQ test split, measured 2026-08-10 on
machine **M1**. Written now, while the run is fresh, rather than after a
trajectory fit starts producing bad curves in Phase 2.

**Why this document exists.** PCK is a threshold count, so it collapses the shape
of the error into one number. On this split the median error is 1.12 px and the
mean is 31.81 px, which is two different populations reported as one. A
trajectory fit is far more sensitive to a 1700 px outlier than to a 3 px wobble,
so the tail is the part that matters downstream and PCK is exactly the metric
that hides it.

Same run and same configuration as `REPRO-RESULTS.md`: `segformerpp_b0`, 743
frames, RGB input, fp32, batch size 1.

---

## 1. The error is bimodal

| Percentile | Error |
|---|---|
| p50 | 1.12 px |
| p75 | 2.02 px |
| p90 | 8.05 px |
| p95 | 72.33 px |
| p99 | 1059.45 px |
| max | 1720.15 px |
| mean | 31.81 px |

The jump from p90 at 8 px to p99 at 1059 px is the whole story. Binned:

| Error band | Frames | Share |
|---|---|---|
| 0 to 2 px | 556 | 74.83 % |
| 2 to 5 px | 89 | 11.98 % |
| 5 to 10 px | 30 | 4.04 % |
| 10 to 20 px | 25 | 3.36 % |
| 20 to 100 px | 9 | 1.21 % |
| **over 100 px** | **34** | **4.58 %** |

**43 of 743 frames miss by more than 20 px, and 34 of those 43 miss by more than
100 px.** The tail is not a gradual falloff. Failures are not degraded
localisation, they are the detector finding a different object.

Outlier rate: **5.79 %**, 43 of 743, 95 percent Wilson interval [4.32, 7.70].

The p50 to p75 range shows the other half of this: when the detector is right it
is right to within about two pixels, on a ball roughly 20 px across.

---

## 2. What the mislocalized frames have in common

### Confirmed: the detector fires on small bright round distractors

Three of the 43 outliers were rendered with the ground truth and the prediction
drawn on the frame and inspected directly. In each the prediction landed on a
small, bright, round, high contrast object that is not the ball:

| Frame | Error | Where the prediction landed |
|---|---|---|
| video 01, frame 971 | 1720 px | A row of small round LEDs in the arena lighting strip, top left corner, far above the playing area |
| video 01, frame 5852 | 1194 px | A small white object at a player's hip, on the far side of the table from the ball |
| video 01, frame 5736 | 309 px | A small white object at a player's hip, again |

Three frames is three frames. It is direct evidence for those three, and
consistent with every aggregate below, but it is not a survey of all 43. The
rendered frames were written outside the repository and are not committed, per
hard rule 4.

### Confirmed: predictions leave the playing area

Correct predictions occupy a narrow vertical band. Gross ones do not.

| Group | y range | Share below y=200 | Share above y=900 |
|---|---|---|---|
| Within 20 px | 330 to 715 | 0.0 % | 0.0 % |
| Over 100 px | 60 to 938 | 2.9 % | 11.8 % |

Ground truth y over the whole split spans 355 to 733. Every correct prediction
stays inside that band; the gross ones escape it in both directions, into the
crowd and lighting rig above and the near floor below. Nothing in the model
constrains a detection to the table region, and nothing needs to for PCK.

> **The interval 330 to 715 is fitted to the evaluation set and must not be
> carried forward as a constant.** It is not a property of table tennis. It is
> the observed range of correct predictions on these 743 frames, which means the
> frames that would score a filter built from it are the frames that chose it.
> Any filter using this literal is reported on its own training data. See
> section 4a for what Phase 2 does instead.

### Confirmed: the same few locations recur

**19 of the 34 gross predictions land within 50 px of another gross
prediction.** Single link clustering at 50 px gives clusters of 4, 4, 4 and 3
frames. The 4 frame clusters in video 01 sit at (1568, 927), (1528, 653) and
(761, 554), and the frames inside a cluster are not consecutive.

A distractor that wins once tends to win again whenever the ball is hard to see.
That matters for Phase 2: the errors are not independent draws, so averaging
across a rally will not wash them out.

### Suggestive: the ball is moving faster when it fails

| Group | Median ball speed | Mean | p90 | n |
|---|---|---|---|---|
| Outliers | 27.68 px/frame | 31.19 | 58.60 | 35 |
| Rest | 16.81 px/frame | 22.41 | 45.69 | 648 |

Speed is measured from the annotated ball position one frame either side, so it
is ground truth rather than inferred. A 1.65x difference in medians on n=35 is a
real signal but a soft one, and it is a plausible mechanism rather than a
demonstrated cause: a fast ball is fainter and more smeared, so a competing
bright object can win the heatmap.

### Suggestive but thin: motion blur

The annotations bound the motion blur streak with `blur min` and `blur max`, so
this is measurable rather than a proxy.

| Group | Median streak | Mean | n with annotation |
|---|---|---|---|
| Outliers | 20.75 px | 30.52 | 10 |
| Rest | 13.32 px | 20.26 | 226 |

**Only 10 of the 43 outliers carry a blur annotation**, because blur endpoints
are annotated on about 10 percent of frames overall. The direction agrees with
the speed finding and the magnitude is similar, but n=10 does not support a
claim on its own.

### Refuted: temporal lock-on

The obvious hypothesis, that the detector reports where the ball was one frame
earlier or later, is wrong.

| Group | Within 5 px of a neighbouring frame's ball | Within 20 px |
|---|---|---|
| Outliers | **0 of 43 (0.0 %)** | 5 of 43 (11.6 %) |
| Rest | 40 of 684 (5.8 %) | 440 of 684 (64.3 %) |

Checked against annotated ball positions at offsets from -5 to +5 frames. Not a
single outlier lands on the ball's own trajectory. Whatever the detector found,
it is not the ball at the wrong time.

The 64.3 percent figure for the rest is not a comparison of like with like: those
predictions are correct, and the ball only moves about 17 px per frame, so being
within 20 px of a neighbour is nearly automatic. The row that carries the finding
is the zero.

### Not a factor: distance to the frame edge

| Group | Median distance from ground truth to nearest frame edge |
|---|---|
| Outliers | 444 px |
| Rest | 483 px |

No meaningful separation. Failures are not a border or cropping effect.

### Could not be tested: table geometry

Whether the ball sits near a table edge or line was the natural next hypothesis,
since a white table line is another small bright object. It cannot be tested on
this split: table keypoints are annotated on very few frames, and only **2 of the
43 outliers and 3 of the 700 others** carry any. Reported as untested rather
than as a null result.

**Closed as an open question on 2026-08-11, and not because it was answered.**
n=2 does not support a result in either direction, so this was never a decision
waiting on a judgement call; it was a question the available data cannot address.
Carrying it as open implied someone could resolve it by thinking harder, which is
the thing that keeps a stale item on a list. It reopens in Phase 2, on the
specific condition that keypoints exist for the frames in question, whether from
denser annotation or from the per frame calibration Phase 2 builds for the
homography. Until that condition holds there is nothing to decide.

### Failures are isolated, not sustained

Grouping outliers that fall within 3 frames of each other:

| Cluster size | Count |
|---|---|
| 1 frame | 28 |
| 2 frames | 6 |
| 3 frames | 1 |

35 clusters from 43 outliers. **The dominant case is a single bad frame
surrounded by good ones**, which is the best possible news for a trajectory fit.
The 6 pairs and 1 triple are the harder case.

---

## 3. By video

| Video | Match type | fps | n | Outliers | Rate | 95% CI | Median error |
|---|---|---|---|---|---|---|---|
| 01 | men's doubles | 50 | 461 | 28 | 6.07 % | [4.24, 8.64] | 1.29 px |
| 03 | mixed doubles | 30 | 85 | 9 | 10.59 % | [5.67, 18.91] | 0.81 px |
| 10 | women's singles | 50 | 197 | 6 | 3.05 % | [1.40, 6.48] | 0.88 px |

Two things worth noticing, and one trap.

**The two doubles matches fail two to three times as often as the singles match.**
Four players give more limbs, more occlusion and more small bright objects. That
ordering is what the distractor finding predicts. It is **not established**: the
intervals for videos 01 and 03 overlap heavily, and video 10 overlaps video 01
as well. With three videos, one of them at n=85, this is a hypothesis for a
larger corpus, not a result.

**Video 03 is confounded.** It is the only 30 fps video in the split, so its ball
travels further per frame and blurs more. Frame rate and doubles cannot be
separated here, because they coincide in the same single video.

**The trap.** Video 03 has the **lowest** median error, 0.81 px, and the
**highest** outlier rate. It is simultaneously the most precise and the most
likely to fail catastrophically. Any ranking of these videos by median error, or
by PCK at a tight tolerance, puts video 03 first. Any ranking by usable
trajectories puts it last.

---

## 3a. A principle, not a note about one video

**Median error and outlier rate can rank the same sources in opposite orders.
Choosing between them decides which data looks usable, so the choice has to be
made before the ranking is read, and stated next to it.**

Video 03 is the worked example rather than the point. It is best on median error
at 0.81 px and worst on outlier rate at 10.59 percent, out of three sources. That
is not a paradox and it is not noise: the two statistics answer different
questions. Median error asks how good a typical detection is. Outlier rate asks
how often the detector finds the wrong object entirely. A source can be sharp
and unreliable at once, and this one is.

Three consequences, all of which apply well beyond ball detection.

**A single quality number cannot rank sources.** Any leaderboard here, per video,
per match, per player, per model variant, has to carry both a central tendency
and a tail statistic, or it is asserting an ordering that a different and equally
reasonable metric reverses. This is the same failure as PCK hiding the tail,
one level up.

**The metric has to be fixed before the ranking is looked at.** Picking the
statistic after seeing which ordering it produces is choosing the answer, and it
is indistinguishable from the `claim_gates` violation hard rule 3 forbids. If a
ranking is going to be published, the statistic behind it is a decision made in
advance and recorded, like a gate threshold.

**Downstream purpose decides which one is right, and it is usually the tail.**
For a trajectory fit, outlier rate is the number that matters: 34 frames at over
100 px will wreck rallies that a 1 px median cannot rescue. For a claim about
localisation precision, the median is the honest one. Neither is generally
correct. What is not acceptable is quoting whichever happens to be more
flattering, or quoting one without saying the other exists.

---

## 4. What this means for Phase 2

**A trajectory fit must reject outliers, not average them.** A single 1700 px
point will drag a least squares fit badly. Since 28 of 43 failures are isolated
single frames, a physically constrained fit with rejection should recover most
rallies.

**Upstream already assumes this.** `inference/utils.py` `filter_trajectory_ball`
runs two different detectors and drops any frame where they disagree by more than
20 px, or where either flags the ball invisible. That is upstream's own answer to
this failure mode, and it costs a second forward pass per frame. Worth measuring
before adopting, because our preprocessing fixes bought 1.71x and a second
detector would spend most of it.

**Detection quality has to be reported per rally, not per video.** The clustering
result says errors are not independent. A rally that happens to contain a 3 frame
cluster is a rally whose bounce placement is wrong, and pooling across a match
hides it. Whatever `eval_runs` rows Phase 2 writes for trajectory quality need a
stratum, which the schema already supports.

**A play area constraint is available, and it is not free.** Every correct
prediction on this split falls inside a band, and gross failures leave it. The
constraint is not implemented and the band from section 2 cannot be used as its
threshold. Section 4a is the decision and the reasoning, because the reasoning is
the part that generalises.

**PCK alone will not catch a regression in the tail.** A change that moved ten
frames from 1 px to 15 px error would leave PCK@20 untouched. Trajectory work
needs the error distribution, not the threshold count.

---

## 4a. Decision: the distractor filter is deferred, and the band does not survive

Decided 2026-08-11, before any database existed, so that the reasoning is
attached to the evidence rather than living in a chat log.

**The decision.** The y-band plus temporal continuity filter is not built now.
When Phase 2 builds it, the threshold is derived from held-out footage or taken
from table calibration as a physical prior. The literal 330 to 715 is not
carried forward under any circumstances.

**The first reason given for this was wrong, and the wrong version is recorded
here because it is the more tempting one.** The original argument was that
building the filter would contaminate the reproduction number. It would not. The
reproduction PCK is measured, written down in `REPRO-RESULTS.md`, and closed.
Nothing built afterwards reaches back and changes what those weights scored on
those frames. Treating a finished measurement as something later work can spoil
is a superstition, and acting on it forbids harmless things while leaving the
actual hazard unnamed.

**The actual hazard is one number, and it is the threshold.** The band 330 to 715
in section 2 is the observed y range of correct predictions on the 743 test
frames. It is a parameter fitted to the evaluation set. A filter carrying it and
scored on those same frames is reporting training performance under an
evaluation label, and the resulting figure would be neither the reproduction
number nor a new result, just an unlabelled mixture of the two.

**The consequence that follows only from the corrected reason.** Because the
contamination is in the constant and not in the act of building, it does not
wash out by waiting. Deferring the filter to Phase 2 and then implementing it
with `330 <= y <= 715` produces exactly the tainted number, later. Even measuring
that filter on fresh held-out frames does not clean it: the threshold still came
from the test split, so the held-out figure reports a value chosen with knowledge
of the evaluation data. The band has to be re-derived from footage that has never
been scored, or replaced by a geometric bound from the calibration Phase 2 builds
anyway, which is preferable because it is a physical fact about where a table is
rather than a fit to anything.

**What is safe to reuse.** The qualitative findings, that gross predictions leave
the playing area, that distractors recur at fixed locations, and that 28 of 43
failures are isolated frames. Those motivate building a filter at all. They do
not supply its numbers.

**Resolved in Phase 2a, 2026-08-12, the way this section said it had to be.**
The filter was built from the calibration rather than from the band. The
geometric half is `calibration.is_plausible_ball`, a ray through a box of
regulation table dimensions plus a fixed margin, and the temporal half is the
two speed bounds in `api/services/rally.py`, both derived from the maximum speed
of a table tennis ball. **No constant in either came from the 743 evaluation
frames**, and 330 to 715 appears nowhere in the code.

It has now been measured on footage that has never been scored, the whole of
three head clips: the geometric half keeps 87.5 to 95.8 percent of frames inside
annotated rallies and 40.7 to 80.8 percent of frames outside one, and all four
vetoes together keep 72.3 to 74.6 percent against 10.8 to 48.9 percent. Numbers
and denominators are in `PROJECT-STATE.md`. That is the figure this file said
should not be quoted until it existed.

**Test that will hold this.** When the filter lands, its threshold arrives from a
named source that is not this document, and the source is recorded in the
`eval_runs` row alongside the result. A threshold with no recorded provenance is
the same failure as a `claim_gates` value edited after seeing a number, which
hard rule 3 forbids.

---

## 5. What was not examined

- 40 of the 43 outlier frames were not viewed individually. The aggregate
  evidence covers all 43; the visual identification of the distractor covers 3.
- Heatmap peak activation was not recorded per frame. Whether failures come with
  a low confidence peak, which would make them cheaply filterable, is unknown
  and would need a re-run that saves it.
- `segformerpp_b2` and `wasb` were not run. Whether they fail on the same frames
  is the question upstream's two model filter depends on, and it is unanswered
  here.
- The val split was not touched. Everything above is the test split only.
