# Engineering Standards

Publishing and measurement rules for every public repo in this profile. Derived
from analyzing five hackathon-grade repos plus what they leave out.

Last updated: 2026-08-10

---

## Part 1 — The README pattern

Apply in this order.

### Above the fold (the first screen, before any scrolling)

1. **`# ProjectName`** — nothing else on that line.
2. **One italic sentence** saying what it does, centered. Not what it's built
   with. What it *does*, for whom.
3. **Credential line if you have one** — award, live user count, publication.
   Centered. Skip entirely if you don't have one; a fake credential is worse
   than none.
4. **Demo GIF.** Non-negotiable. The single highest-value element in the entire
   README. The viewer must see the thing working within two seconds of landing,
   before reading a word of prose.

### Body, in order

5. **Links block** — live URL, video demo, slide deck. At least two.
6. **Tech stack as an image**, not a bullet list. A simple diagram beats a
   comma-separated list of logos.
7. **Features** — written as outcomes ("scan a medication to get clear
   instructions"), not implementation notes ("uses OCR pipeline").
8. **Attribution for anything borrowed**, at the top of the body and not in a
   footnote. Name the paper, the repo, and the authors. Credibility comes from
   the layer built on top, never from implying a downloaded model was trained
   here.
9. **Multiple GIFs**, one per major workflow, in a table if there are three or
   more. Caption each with the workflow name and the key tech.

### Rules

- Every repo uses the same template. Visual consistency makes a profile read as
  a body of work rather than a pile of assignments.
- Host GIFs via GitHub user-attachments (drag into an issue, copy the URL)
  rather than committing large binaries.
- Never commit third-party video, datasets, credentials, or `.env` files. Commit
  source URLs, timestamps, and labels instead, plus a fetch script.

### The demo-GIF conflict, and how to resolve it

Rule 4 and the third-party media rule collide whenever the source footage
belongs to someone else. Order of preference:

1. **Self-generated footage.** Film it, screen-record it, synthesize it. Removes
   the question entirely and usually costs under an hour.
2. **Third-party footage, short and annotated**, hosted via user-attachments and
   never committed. The transformative overlay is the strongest factor in a fair
   use argument. Accept the exposure knowingly.
3. Never rely on a duration rule. **There is no length-based safe harbor in US
   copyright law.** A short clip is not automatically fair use.

If a project's only possible demo footage is third-party, that is a fact about
the project worth noticing at design time rather than at publish time.

---

## Part 2 — What most repos skip

Hackathon-grade repos structurally cannot do these, and that is where the
differentiation lives.

- **How to run it.** Clone, install, run, in three commands. If a stranger can't
  get it running in five minutes, the repo is a screenshot.
- **A measured number with a denominator.** Not "fast" or "accurate." "94%
  bounce-detection recall on 210 hand-labeled bounces, 95% CI [90%, 97%]."
- **The evaluation method**, briefly. How the ground truth was built and how big
  the sample is. A number without a denominator is decoration.
- **Known limitations and failure modes.** Where it breaks, stated plainly.
  Counterintuitively this *increases* credibility, because it proves the thing
  was tested rather than demoed on the happy path.
- **One architecture decision and its tradeoff.** Why this approach over the
  obvious alternative. Two sentences, not an essay.
- **Tests, and the count.** `pytest -q` output in the README is cheap proof.

> Most READMEs answer "what did you build." Mine should also answer
> "does it work, and how do you know."

**Caveat, learned 2026-08-10.** These were assumptions until I audited a
comparison repo's source directly. Most held. One did not: that repo shipped
`.env.example` files and deployment docs, so "how to run it" is **not**
automatically a differentiator. Verify per comparison rather than assuming.

---

## Part 3 — Pre-publish checklist

Run before any repo goes public or onto the resume.

**Hygiene, done at repo creation and not retrofitted**

- [ ] `.gitignore` is the **first commit**, before any file that could touch data
- [ ] `git log --all --full-history -- '*.env'` returns nothing
- [ ] Exactly one remote, named after the project. **Never one named after an
      employer.**
- [ ] `.env.example` committed for every service
- [ ] No credentials, datasets, media, or model weights in the tree
- [ ] No internal, employer, or NDA-covered material anywhere in the repo,
      including planning docs and commit messages

**Substance**

- [ ] Fresh clone into a clean directory runs successfully
- [ ] README follows the Part 1 structure
- [ ] Demo GIF is above the fold, and its rights question is resolved
- [ ] At least one measured number, with its denominator and interval
- [ ] Limitations section exists and is honest
- [ ] Attribution for every borrowed model, dataset, or implementation
- [ ] Tests pass and the count is in the README
- [ ] CI green on a clean checkout
- [ ] Resume bullets match what the repo actually does, with no unearned claims

**Profile**

- [ ] Repo description and topics filled in on GitHub (shows in profile cards)
- [ ] Pinned if it's a top-two project
- [ ] Repo is **public**. A private repo has zero visibility and cannot satisfy
      the two boxes above

---

## Part 4 — Claims discipline

- **No number without a denominator.** Any rate that reaches a README, a UI, a
  resume, or a conversation carries its n and an interval.
- **Sample-size thresholds are chosen before results are seen**, with the
  rationale written down. Never adjust a threshold after looking at a number.
- **Gate below threshold, and render the gap as progress**, not as a finding.
  "47 of 150 labels needed" is more honest and more useful than a wide interval.
- **Enforce gating in the system, not in the discipline of whoever writes the
  README.** If the API can only emit a value with its denominator or a gated
  shape, the rule cannot be forgotten under deadline.
- **Label before viewing model output.** Reviewing predictions and marking them
  right or wrong anchors to the model and silently inflates accuracy. Freeze the
  label set before the harness runs.
- **Log ambiguous cases; never resolve them silently.** An ambiguous field or
  boundary definition produces "errors" that are really spec bugs, and they
  contaminate the number in a direction you cannot recover.
- **Separate wrong from hallucinated from correctly absent.** Most evals collapse
  these. A null is cheap; a confident wrong value is expensive.
- **Report the population-weighted estimate alongside the pooled one.** The gap
  between them is the finding, not a footnote.
- **Never invent a composite metric** (quality score, efficiency index) with
  nothing to validate against. That is inference rendered as measurement.
- **A measured null result is publishable** and is a better interview story than
  an unmeasured win.
- **Do not write a number into any document before it is measured.** Placeholder
  brackets rot, and the fill rarely comes.
- **Audit differentiation claims against source, not against READMEs.** Any
  claim of the form "the alternative doesn't do X" gets verified in the codebase
  before it ships.
