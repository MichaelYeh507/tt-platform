"""The title parser, on the four real corpus titles and the shapes that break.

The parser was written after fetching all four titles, which is the order the
house rule asks for: measure the input before designing a rule on it. These
fixtures are those titles verbatim, so a channel format change fails here
rather than silently writing junk into matches.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from derive_match_titles import parse_wtt_title  # noqa: E402


class TestTheFourCorpusTitles:
    def test_mens_doubles_with_full_match_prefix(self):
        parsed = parse_wtt_title(
            "FULL MATCH | FAN Zhendong / WANG Chuqin vs BOLL Timo / "
            "FRANZISKA Patrick | MD R32 | #ITTFWorlds2021"
        )
        assert parsed.sides == [
            ["FAN Zhendong", "WANG Chuqin"],
            ["BOLL Timo", "FRANZISKA Patrick"],
        ]
        assert parsed.category == "MD R32"
        assert parsed.event == "ITTFWorlds2021"

    def test_mixed_doubles_with_no_prefix_and_compact_sides(self):
        parsed = parse_wtt_title(
            "Pistej/Kukulkova vs Coton/Lutz | XD SF | WTT Feeder Havirov 2025"
        )
        assert parsed.sides == [["Pistej", "Kukulkova"], ["Coton", "Lutz"]]
        assert parsed.category == "XD SF"
        assert parsed.event == "WTT Feeder Havirov 2025"

    def test_womens_singles(self):
        parsed = parse_wtt_title(
            "FULL MATCH | Chen Xingtong vs Annett Kaufmann | WS R64 | "
            "#ITTFWorlds2025"
        )
        assert parsed.sides == [["Chen Xingtong"], ["Annett Kaufmann"]]
        assert parsed.category == "WS R64"
        assert parsed.event == "ITTFWorlds2025"

    def test_mens_singles_final(self):
        parsed = parse_wtt_title(
            "FULL MATCH | Fan Zhendong vs Wang Chuqin | MS F | #WTTChongqing 2024"
        )
        assert parsed.sides == [["Fan Zhendong"], ["Wang Chuqin"]]
        assert parsed.category == "MS F"
        assert parsed.event == "WTTChongqing 2024"


class TestShapesThatMustNotGuess:
    def test_a_title_with_no_vs_yields_no_sides(self):
        parsed = parse_wtt_title("Top 10 Points of 2025 | WTT")
        assert parsed.sides == []
        # The verbatim title is still usable; the event falls back to the
        # last non-furniture segment.
        assert parsed.raw == "Top 10 Points of 2025 | WTT"

    def test_an_empty_title_yields_nothing(self):
        parsed = parse_wtt_title("")
        assert parsed.sides == []
        assert parsed.event is None
        assert parsed.category is None

    def test_a_bare_vs_title_still_finds_both_sides(self):
        parsed = parse_wtt_title("A vs B")
        assert parsed.sides == [["A"], ["B"]]
        assert parsed.event is None

    def test_three_way_vs_is_refused_rather_than_split_wrong(self):
        parsed = parse_wtt_title("A vs B vs C | MS F | Event")
        assert parsed.sides == []
