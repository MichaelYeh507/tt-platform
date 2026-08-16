-- 0008_player_portraits.sql
--
-- A portrait for a player is a video's own thumbnail, cited by the video's
-- URL and verbatim title. The chain is the one the owner approved for titles
-- and match cards: the video's title names the player, the thumbnail is the
-- same document's card image, and the browser hotlinks it from the host's
-- CDN. Nothing is downloaded, stored, or committed, so hard rule 4 is not
-- engaged.
--
-- What a row can and cannot say:
--
--   portrait_video_url    the citation. For corpus players this is the
--                         corpus video's own source_url; for players who
--                         appear only in doubles here, a looked-up video of
--                         theirs whose title names them.
--   portrait_video_title  the title verbatim, fetched from the host at write
--                         time. Verbatim is the citation; an edited title
--                         would be a claim of ours.
--   portrait_side         'left', 'right' or 'full': which part of the
--                         thumbnail shows this player. A display crop chosen
--                         by a human who looked, never inferred from title
--                         order by code.
--   portrait_confirmed_at when the owner visually confirmed the face against
--                         corpus footage. Null means candidate. This exists
--                         because a name match alone cannot close identity:
--                         two Lutz sisters both play internationally, and
--                         the search surfaced the wrong one first.

begin;

alter table players
  add column portrait_video_url   text,
  add column portrait_video_title text,
  add column portrait_side        text,
  add column portrait_confirmed_at timestamptz;

alter table players
  add constraint players_portrait_side
  check (portrait_side in ('left', 'right', 'full'));

comment on column players.portrait_video_url is
  'Citation for the portrait: a video whose title names this player. The '
  'thumbnail is hotlinked from the host at render time and never stored.';
comment on column players.portrait_video_title is
  'The cited video''s title, verbatim from the host at write time.';
comment on column players.portrait_side is
  'Which part of the thumbnail shows this player. Chosen by a human who '
  'looked; title order is a layout convention, not a fact.';
comment on column players.portrait_confirmed_at is
  'When the owner confirmed the face against corpus footage. Null means the '
  'row is a candidate.';

commit;
