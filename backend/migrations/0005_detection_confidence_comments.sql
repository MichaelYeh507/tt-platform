-- What `detections.visible` and `detections.confidence` actually mean.
--
-- **Upstream's visibility flag is 1 for every input, unconditionally.** In
-- `tabledetection/helper_tabledetection.py::extract_position_torch_gaussian`,
-- the flag is set to KEYPOINT_INVISIBLE when the peak heatmap activation is
-- below the 0.1 threshold and then, at the end of the same loop body, it is
-- overwritten with KEYPOINT_VISIBLE on every path. An all zero heatmap comes
-- back flagged visible. `tests/test_ball_detector.py` pins that behaviour so a
-- fix upstream shows up as a failing test rather than as a silent change of
-- meaning.
--
-- That matters more here than it sounds. The detector returns the argmax of a
-- heatmap whatever the frame contains, so on a crowd shot it still reports a
-- position, and a column named `visible` that is true for every row invites
-- exactly the filter it cannot perform. Rally segmentation is the first thing
-- to need that distinction and `src/api/services/rally.py` gets it from
-- geometry and motion instead, not from this column.
--
-- Two consequences are recorded rather than fixed by editing history:
--
--   * Rows written before this migration carry upstream's flag verbatim, so
--     `visible` is true in all of them and means nothing. Rows written after it
--     carry `peak >= 0.1`, which is what upstream's threshold was for.
--
--   * `docs/REPRO-RESULTS.md` reports "predictions flagged visible: 743 of
--     743" as though it were a filter. It was a count of the whole split. The
--     PCK values are unaffected, because the denominator was the whole split
--     either way and upstream's own PCK function agrees with the counts, but
--     the sentence describing it is wrong and the document says so now.
--
-- `confidence` is the peak activation itself. **It is not bounded by 1**: the
-- model regresses a Gaussian and nothing normalises the output, so the measured
-- range over 299 frames of video 10 is 0.738 to 1.086 and over the head clips
-- it reaches 1.128. Reading it as a probability is wrong twice over, once for
-- the range and once because nothing has calibrated it. It is stored because
-- it is the only quantity the model produces that says how strongly it found
-- something, and it is stored raw. It is **not** a probability, it is not
-- calibrated against anything, and nothing may report it as one: measured over
-- 15,017 frames of broadcast footage, the whole of three head clips, it is at
-- least 0.5 on 1762 of 1762 frames inside annotated rallies and on 13,193 of
-- 13,255 frames outside them, so it does not separate a rally from a crowd shot
-- and no threshold on it will.
--
-- Comments are metadata, so this migration is two statements and no schema
-- change.

comment on column detections.visible is
  'Peak heatmap activation reached 0.1. Rows written before migration 0005 '
  'carry upstream''s own flag instead, which is unconditionally true and '
  'therefore says nothing; see the migration. Never read this as "the detector '
  'found a ball": it fires on every frame of a crowd shot too.';

comment on column detections.confidence is
  'Peak activation of the predicted heatmap, stored raw. Not a probability, '
  'not calibrated, and not bounded by 1: the measured range on this corpus is '
  '0.738 to 1.128. Measured on broadcast footage it is high both inside and '
  'outside rallies, so it is evidence about the heatmap and not about whether '
  'play is happening.';
