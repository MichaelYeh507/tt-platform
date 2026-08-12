-- The coordinate frame, written where a reader will find it.
--
-- `0001_init.sql` comments `bounces.x_m` as "table coords, metres from
-- near-left corner". The code does not do that and should not: it measures from
-- the **centre of the table**, which is upstream's convention in
-- `tabledetection/helper_tabledetection.py`, is the frame the 13 keypoints are
-- defined in, and makes `side` the sign of x rather than a comparison against
-- half the table length.
--
-- A corner origin is not merely a different choice, it is a worse one here. It
-- would mean a translation between the keypoints and every stored coordinate,
-- applied in one direction on write and the other on read, and an axis
-- convention that agrees with nothing upstream. `FAILURE-MODES` is full of bugs
-- that look like plausible numbers; a half-table offset is exactly that shape.
--
-- 0001 is applied to both projects, so it is not edited. A comment is metadata
-- and setting it here is additive, which is the whole reason this migration is
-- three statements and no schema change.
--
-- The frame, once, for all of these:
--
--     origin  the centre of the table
--     x       along the length, -1.37 near camera to +1.37 far
--     y       across the width, +0.7625 left to -0.7625 right
--     z       height above the playing surface, so 0 is the surface itself
--
-- y positive to the left is upstream's, kept rather than corrected. An axis flip
-- between our code and the detector's leaves every magnitude right and puts
-- every bounce in the wrong half.

begin;

comment on column bounces.x_m is
  'Metres along the table length from its centre. Negative is the near half, '
  'positive the far half, so side is the sign of this. Not measured from a '
  'corner: see migration 0004.';

comment on column bounces.y_m is
  'Metres across the table width from its centre, positive to the left, '
  'matching the keypoint convention in tabledetection.';

comment on column bounces.side is
  'Which half the bounce landed in. Redundant with the sign of x_m and kept '
  'because a query for it should not have to know the frame.';

comment on column trajectories.points is
  'Array of {t, x, y, z}. Metres in the table centred frame, z measured from '
  'the playing surface rather than the floor, t in seconds from the rally '
  'start. Keypoint z in tabledetection is measured from the floor instead, and '
  'the offset between them is the table height, 0.76 m.';

comment on column calibrations.homography is
  '3x3 mapping homogeneous pixels to homogeneous metres on the playing '
  'surface, which is the plane z = 0 in the trajectory frame. Valid only for '
  'points actually on that plane: a ball in flight projects to where its ray '
  'meets the surface, which is not where the ball is.';

comment on column calibrations.keypoints is
  'The 13 table keypoints in image pixels, indexed by the upstream ordering. '
  'Points 9 and 10 are the net top corners and are 0.1525 m above the playing '
  'surface, so they take no part in the homography; they are the vertical '
  'reference the camera pose is checked against.';

commit;
