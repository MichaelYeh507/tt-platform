-- 0006_poses.sql
--
-- Player poses, per frame and per person, written by the `pose` job kind that
-- 0001 already admits in jobs.kind. The engine behind it is torchvision's
-- Keypoint R-CNN in src/engines/pose_torchvision.py, chosen by the project
-- owner on 2026-08-15 from the shortlist src/engines/pose.py recorded when the
-- choice was deferred.
--
-- The shape mirrors detections: keyed by job_id so re-runs coexist and a
-- reader picks the newest, and carrying the model's own output with nothing
-- derived from it. Stroke classification reads poses and writes to strokes;
-- nothing in this table is a metric and no rate is computed from it.

begin;

create table poses (
  id            bigserial primary key,
  job_id        uuid not null references jobs(id) on delete cascade,
  frame_idx     int not null,
  -- Rank within the frame in the detector's own order, which is descending
  -- person score. Not an identity: person 0 on one frame and person 0 on the
  -- next are matched by nothing, and pretending otherwise would be tracking,
  -- which is not built.
  person_idx    int not null,
  -- The detector's confidence this is a person at all, in [0, 1].
  score         numeric not null,
  -- 17 entries in COCO order, each [x_px, y_px, joint_score]. The joint score
  -- is the raw keypoint heatmap value: unbounded, sometimes negative, and NOT
  -- a probability. It is stored untransformed because squashing it into [0,1]
  -- would manufacture a calibrated-looking confidence that does not exist.
  keypoints     jsonb not null,

  constraint poses_person_idx_nonneg check (person_idx >= 0),
  constraint poses_score_range check (score >= 0 and score <= 1)
);

create index on poses (job_id, frame_idx);

comment on table poses is
  'Keypoint R-CNN output per frame and person. Model output, not measurement: '
  'stroke_side_accuracy is the gated metric that will eventually check what is '
  'derived from these, and it has 0 of its 200 labels.';
comment on column poses.keypoints is
  '17 [x_px, y_px, heatmap_score] in COCO order per src/engines/pose.py. '
  'heatmap_score is not a probability and has no fixed range.';

-- RLS, following detections exactly: a pose belongs to whoever owns the video
-- its job ran over.
alter table poses enable row level security;

create policy "own poses" on poses
  for all using (owns_job(job_id)) with check (owns_job(job_id));

-- 0002's blanket grant ran before this table existed, so the grant is restated
-- here for the same reason 0002 states it: with no grant, a denied write would
-- prove only that the grant was missing, and the RLS tests must test RLS.
grant select, insert, update, delete on poses to anon, authenticated, service_role;
grant usage, select on sequence poses_id_seq to anon, authenticated, service_role;

commit;
