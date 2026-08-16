-- 0007_match_players.sql
--
-- Which players a match's source title names, as a join table. Written by
-- scripts/link_players.py, which parses matches.title with the same parser
-- that derived the player rows (scripts/derive_match_titles.py, owner
-- approved 2026-08-15): the stored title is the source video's own title
-- verbatim, so linking a player to a match through it is the same provenance
-- as the player's name itself.
--
-- This table exists because matches.player_near and player_far cannot carry
-- the fact. Near and far are spatial claims about which end a player stood
-- at, the title does not contain them, and they stay null. What the title
-- does state is which side of the ' vs ' a name appeared on, which is a draw
-- side and is recorded as such.

begin;

create table match_players (
  match_id    uuid not null references matches(id) on delete cascade,
  player_id   uuid not null references players(id) on delete cascade,
  -- 1 or 2: the side of the ' vs ' in the source title that named this
  -- player. A fact about the title, not about the camera or the table.
  title_side  smallint not null,
  primary key (match_id, player_id),

  constraint match_players_side check (title_side in (1, 2))
);

comment on table match_players is
  'Players a match''s source title names. Derived from matches.title, which is '
  'the source video''s own title verbatim; provenance, not inference. '
  'player_near/player_far on matches remain null because the title carries no '
  'spatial fact.';
comment on column match_players.title_side is
  'Which side of the '' vs '' named this player: 1 for the left side, 2 for '
  'the right. A draw side from the title, never a camera end.';

-- RLS: a link is visible to whoever owns the match it points at. The helper
-- follows 0002's security definer pattern so the ownership join is not itself
-- filtered by RLS.
create or replace function owns_match(p_match_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1 from matches m
     where m.id = p_match_id and m.created_by = auth.uid()
  );
$$;

alter table match_players enable row level security;

create policy "own match players" on match_players
  for all using (owns_match(match_id)) with check (owns_match(match_id));

-- 0002's blanket grant ran before this table existed, so the grant is restated
-- here for the same reason 0002 states it: with no grant, a denied write would
-- prove only that the grant was missing, and the RLS tests must test RLS.
grant select, insert, update, delete on match_players
  to anon, authenticated, service_role;

commit;
