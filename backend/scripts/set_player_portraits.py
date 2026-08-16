"""Write the portrait candidates onto the player rows.

Second candidate set, 2026-08-16: WTT's official headshots, chosen by the
owner over the broadcast thumbnails the first set used (busy card graphics
that read out of place in the product). Each portrait is:

  portrait_source_url    the player's WTT profile page, the document that
                         names them
  portrait_image_url     the site's own headshot file on its CDN, hotlinked
                         by the viewer's browser and never stored here
  portrait_source_label  the host's headshot filename verbatim, which names
                         the player and carries their ITTF id

The IDs came from WTT's own players list (each card's photo filename embeds
the ITTF id); Fan Zhendong and Timo Boll are absent from the current ranked
list, so Fan's id was probed as sequential with Chen Xingtong's and Boll's
was read from his ITTF results profile (player_id 101222), both then
verified against the CDN answering with the right filename.

**Every row this writes is a candidate until the owner confirms the face
against corpus footage** (portrait_confirmed_at stays null here). A name
match cannot close identity by itself: the first set's search surfaced
Camille Lutz where our player is her sister Charlotte, and the WTT list has
both. Sides are 'full' because a headshot shows one person.

A row already confirmed is not overwritten without --force, because an
overwrite would silently discard the confirmation.

Usage:
  python scripts/set_player_portraits.py [--dry-run] [--force]
  python scripts/set_player_portraits.py --confirm-all   # after owner review
"""

from __future__ import annotations

import argparse
import os
import urllib.parse

PROFILE = "https://www.worldtabletennis.com/playerDescription?playerId={id}"
PHOTOS = "https://photofiles.worldtabletennis.com/wtt-media/photos/200px_webp/"

# Roster spelling -> (ITTF id, headshot filename on WTT's CDN, exactly as the
# host serves it). The filename is the citation label once URL-decoded: the
# host's own naming, which names the player.
CANDIDATES: dict[str, tuple[int, str]] = {
    "Chen Xingtong":     (121403, "121403_Headshot_R_CHEN_Xingtong.webp"),
    "Annett Kaufmann":   (135493, "135493_Headshot_R_KAUFMANN_Annett.webp"),
    "FAN Zhendong":      (121404, "121404_Headshot_R_FAN_Zhendong.webp"),
    "WANG Chuqin":       (121558, "121558_Headshot_R_WANG_Chuqin.webp"),
    "BOLL Timo":         (101222, "101222_Headshot_R_BOLL_Timo.webp"),
    "FRANZISKA Patrick": (102832, "102832_Headshot_R_Patrick FRANZISKA.webp"),
    "Pistej":            (107445, "107445_Headshot_R_PISTEJ_Lubomir.webp"),
    "Kukulkova":         (121714, "121714_Headshot_R_KUKULKOVA_Tatiana.webp"),
    "Coton":             (144528, "144528_HEADSHOT_R_COTON_Flavien.webp"),
    # Charlotte, not Camille: the sisters both play, and the French
    # federation's Havirov 2025 entry lists Coton with Charlotte.
    "Lutz":              (135501, "135501_Headshot_R_Charlotte LUTZ.webp"),
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true",
                        help="overwrite rows the owner already confirmed")
    parser.add_argument("--confirm-all", action="store_true",
                        help="stamp portrait_confirmed_at on every player "
                             "with a portrait; run only after the owner has "
                             "reviewed the rendered faces")
    arguments = parser.parse_args()

    import psycopg
    from dotenv import load_dotenv

    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    dsn = os.environ["DATABASE_URL"]

    with psycopg.connect(dsn) as conn:
        if arguments.confirm_all:
            written = conn.execute(
                "update players set portrait_confirmed_at = now() "
                " where portrait_image_url is not null "
                "   and portrait_confirmed_at is null"
            ).rowcount
            # The ITTF id is the same identity claim as the face: the
            # headshot IS that id's photo on WTT's CDN. Confirming the face
            # confirms the id, so it lands here and never before.
            ids = 0
            for name, (ittf_id, _filename) in CANDIDATES.items():
                ids += conn.execute(
                    "update players set ittf_id = %s "
                    " where lower(full_name) = lower(%s) "
                    "   and portrait_confirmed_at is not null "
                    "   and ittf_id is null",
                    (str(ittf_id), name),
                ).rowcount
            conn.commit()
            print(f"confirmed {written} portraits, set {ids} ittf ids")
            return

        for name, (ittf_id, filename) in CANDIDATES.items():
            row = conn.execute(
                "select id, portrait_confirmed_at "
                "  from players where lower(full_name) = lower(%s)",
                (name,),
            ).fetchone()
            if row is None:
                print(f"{name!r}: no player row, skipped")
                continue
            player_id, confirmed_at = row
            if confirmed_at is not None and not arguments.force:
                print(f"{name!r}: already confirmed, skipped "
                      "(--force to overwrite and reset the confirmation)")
                continue

            image_url = PHOTOS + urllib.parse.quote(filename)
            print(f"{name}: {filename}")
            if arguments.dry_run:
                continue
            conn.execute(
                """
                update players
                   set portrait_source_url = %s,
                       portrait_source_label = %s,
                       portrait_image_url = %s,
                       portrait_side = 'full',
                       portrait_confirmed_at = null
                 where id = %s
                """,
                (PROFILE.format(id=ittf_id), filename, image_url, player_id),
            )
        conn.commit()
    print("done" + (" (dry run, nothing written)" if arguments.dry_run else ""))


if __name__ == "__main__":
    main()
