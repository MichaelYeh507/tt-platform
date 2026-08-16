"""The thumbnail URL derivation, which must guess nothing.

`youtube_thumbnail` turns `videos.source_url` into the video's own thumbnail
on YouTube's CDN. The provenance argument only holds if the mapping is exact:
an URL that does not yield exactly an 11 character video id yields None, and
the card renders without an image rather than with a wrong one.
"""

from __future__ import annotations

import pytest

from src.api.services.matches import youtube_thumbnail


class TestTheCorpusShape:
    def test_a_watch_url_yields_the_video_thumbnail(self):
        assert youtube_thumbnail(
            "https://www.youtube.com/watch?v=heviBtSlwbE"
        ) == "https://i.ytimg.com/vi/heviBtSlwbE/hqdefault.jpg"

    def test_an_id_with_underscore_and_hyphen_survives(self):
        # Both appear in real corpus ids: _TP_R2GL16Y and p8jOT2-k_Co.
        assert youtube_thumbnail(
            "https://www.youtube.com/watch?v=_TP_R2GL16Y"
        ) == "https://i.ytimg.com/vi/_TP_R2GL16Y/hqdefault.jpg"

    def test_extra_query_parameters_do_not_leak_into_the_id(self):
        assert youtube_thumbnail(
            "https://www.youtube.com/watch?v=heviBtSlwbE&t=120s"
        ) == "https://i.ytimg.com/vi/heviBtSlwbE/hqdefault.jpg"


class TestOtherHostShapes:
    def test_a_short_url(self):
        assert youtube_thumbnail(
            "https://youtu.be/heviBtSlwbE"
        ) == "https://i.ytimg.com/vi/heviBtSlwbE/hqdefault.jpg"

    def test_an_embed_url(self):
        assert youtube_thumbnail(
            "https://www.youtube.com/embed/heviBtSlwbE"
        ) == "https://i.ytimg.com/vi/heviBtSlwbE/hqdefault.jpg"


class TestShapesThatMustYieldNothing:
    @pytest.mark.parametrize("url", [
        None,
        "",
        "https://example.com/watch?v=heviBtSlwbE",  # not YouTube
        "https://www.youtube.com/watch",            # no id at all
        "https://www.youtube.com/watch?v=short",    # not 11 characters
        "https://www.youtube.com/watch?v=" + "a" * 12,
        "https://youtu.be/",
        "not a url",
    ])
    def test_yields_none_rather_than_a_guess(self, url):
        assert youtube_thumbnail(url) is None
