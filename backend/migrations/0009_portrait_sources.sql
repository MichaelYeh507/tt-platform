-- 0009_portrait_sources.sql
--
-- Generalise the portrait citation from "a video" to "a source document",
-- and let it carry a direct image URL.
--
-- 0008 assumed a portrait would always be a video thumbnail, derivable from
-- the video URL. The owner then chose WTT's official headshots instead: the
-- citation is the player's WTT profile page, and the image is that site's
-- own headshot file on its CDN, whose filename names the player. The image
-- URL is not derivable from the profile URL, so it is stored.
--
-- The posture is unchanged from 0008 and from the match thumbnails: the
-- browser hotlinks the image from the host's CDN, nothing is downloaded,
-- stored or committed, and any theme treatment is applied by the viewer's
-- compositor at render time. A processed copy of the photo would be a
-- redistributed derivative of the host's asset and stays banned.

begin;

alter table players rename column portrait_video_url to portrait_source_url;
alter table players rename column portrait_video_title to portrait_source_label;
alter table players add column portrait_image_url text;

comment on column players.portrait_source_url is
  'Citation for the portrait: a document that names this player, such as a '
  'WTT player profile page or a video whose title names them.';
comment on column players.portrait_source_label is
  'The source''s own text for the citation, verbatim: a video title, or the '
  'host''s headshot filename, which names the player.';
comment on column players.portrait_image_url is
  'Direct URL of the portrait image on the source''s host, hotlinked at '
  'render time and never stored. Null when the image is derivable from '
  'portrait_source_url (a video thumbnail).';

commit;
