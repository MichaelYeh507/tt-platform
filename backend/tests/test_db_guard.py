"""The guard that keeps the schema fixture off the main database.

`tests/conftest.py` drops and recreates the public schema of whatever
TEST_DATABASE_URL names. Until now the only thing standing between that and a
real database was the variable being spelled differently, which is a convention
rather than a guard. These tests assert the guard fires.

They need no database. What is under test is the decision to connect, which has
to be made correctly on a machine that has never been connected.

The URLs below carry invented project refs and invented passwords. Nothing
here is a credential, and nothing may be derived from a real one: a fixture
built by shortening a live password is still that password's prefix.
"""

from __future__ import annotations

import os

import pytest

from urllib.parse import urlsplit

from conftest import _project_ref, _same_database, scratch_database_url

REF_MAIN = "abcdefghijklmnopqrst"
REF_SCRATCH = "uvwxyzabcdefghijklmn"

DIRECT_MAIN = f"postgresql://postgres:pw@db.{REF_MAIN}.supabase.co:5432/postgres"
SESSION_MAIN = f"postgresql://postgres.{REF_MAIN}:pw@aws-0-us-east-1.pooler.supabase.com:5432/postgres"
TXN_MAIN = f"postgresql://postgres.{REF_MAIN}:pw@aws-0-us-east-1.pooler.supabase.com:6543/postgres"
SESSION_SCRATCH = f"postgresql://postgres.{REF_SCRATCH}:pw@aws-0-us-east-1.pooler.supabase.com:5432/postgres"


@pytest.fixture(autouse=True)
def isolate_dotenv(monkeypatch, tmp_path):
    """Read the environment from monkeypatch alone, never from a real .env.

    `src.db._load_dotenv_once` re-reads `backend/.env` on every call, and
    `load_dotenv(override=False)` repopulates anything `monkeypatch.delenv` just
    removed. Without this fixture these tests pass or fail according to what is
    in an untracked file on one developer's machine, which is not a test.
    """
    import src.db

    monkeypatch.setattr(src.db, "BACKEND_DIR", tmp_path)


class TestProjectRef:
    def test_reads_the_ref_from_a_direct_host(self):
        assert _project_ref(DIRECT_MAIN) == REF_MAIN

    def test_reads_the_ref_from_a_pooler_username(self):
        assert _project_ref(SESSION_MAIN) == REF_MAIN
        assert _project_ref(TXN_MAIN) == REF_MAIN

    def test_returns_none_for_a_plain_postgres(self):
        assert _project_ref("postgresql://postgres:pw@localhost:5432/tt") is None

    def test_returns_none_when_a_pooler_user_carries_no_ref(self):
        assert _project_ref("postgresql://postgres:pw@aws-0-us-east-1.pooler.supabase.com:5432/postgres") is None


class TestSameDatabase:
    def test_identical_urls(self):
        assert _same_database(SESSION_MAIN, SESSION_MAIN)

    def test_ignores_surrounding_whitespace(self):
        assert _same_database(f"  {SESSION_MAIN}\n", SESSION_MAIN)

    def test_one_project_through_two_poolers(self):
        """Session and transaction mode differ only by port."""
        assert _same_database(SESSION_MAIN, TXN_MAIN)

    def test_one_project_direct_and_pooled(self):
        """Different host, different username, same database."""
        assert _same_database(DIRECT_MAIN, SESSION_MAIN)

    def test_two_projects_sharing_a_pooler_host_are_distinct(self):
        """The false positive a host comparison would produce.

        Both projects resolve to `aws-0-us-east-1.pooler.supabase.com`. A guard
        that compared hosts would refuse a correctly configured pair, which is
        the failure that gets a guard disabled.
        """
        assert not _same_database(SESSION_SCRATCH, SESSION_MAIN)

    def test_local_postgres_same_database(self):
        a = "postgresql://postgres:pw@localhost:5432/tt"
        b = "postgresql://other:different@localhost:5432/tt"
        assert _same_database(a, b)

    def test_local_postgres_different_database(self):
        a = "postgresql://postgres:pw@localhost:5432/tt"
        b = "postgresql://postgres:pw@localhost:5432/tt_scratch"
        assert not _same_database(a, b)

    def test_default_port_matches_an_explicit_5432(self):
        a = "postgresql://postgres:pw@localhost/tt"
        b = "postgresql://postgres:pw@localhost:5432/tt"
        assert _same_database(a, b)

    def test_unparseable_pair_is_treated_as_the_same(self):
        """Conservative by design.

        Neither URL yields a ref, so the comparison falls back to host, port and
        database name, which are identical. Refusing to run is the safe way to
        be wrong.
        """
        a = "postgresql://postgres:pw@aws-0-us-east-1.pooler.supabase.com:5432/postgres"
        b = "postgresql://postgres:other@aws-0-us-east-1.pooler.supabase.com:5432/postgres"
        assert _same_database(a, b)


class TestAmbiguousUrls:
    """URLs the two parsers read differently.

    `urlsplit` splits userinfo on the last `@`, libpq on the first. A guard that
    compares refs from one parser while the connection is made by the other is
    comparing something nobody will connect to.
    """

    RAW_AT = "postgresql://postgres:pa@ss$word@db.abcdefghijklmnopqrst.supabase.co:5432/postgres"

    def test_urlsplit_and_libpq_disagree_on_an_unencoded_at(self):
        from psycopg.conninfo import conninfo_to_dict

        assert urlsplit(self.RAW_AT).hostname == "db.abcdefghijklmnopqrst.supabase.co"
        assert conninfo_to_dict(self.RAW_AT)["host"] != "db.abcdefghijklmnopqrst.supabase.co"

    def test_the_guard_refuses_rather_than_picking_a_parser(self, monkeypatch):
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.setenv("TEST_DATABASE_URL", self.RAW_AT)
        with pytest.raises(RuntimeError, match="ambiguous"):
            scratch_database_url()

    def test_the_message_says_how_to_fix_it(self, monkeypatch):
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.setenv("TEST_DATABASE_URL", self.RAW_AT)
        with pytest.raises(RuntimeError, match="%40"):
            scratch_database_url()

    def test_a_percent_encoded_password_is_accepted(self, monkeypatch):
        encoded = "postgresql://postgres.uvwxyzabcdefghijklmn:pa%40ss%24word@aws-0-us-east-1.pooler.supabase.com:5432/postgres"
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.setenv("TEST_DATABASE_URL", encoded)
        assert scratch_database_url() == encoded

    def test_an_ambiguous_main_url_is_refused_too(self, monkeypatch):
        """The scratch URL being clean does not make the pair comparable."""
        monkeypatch.setenv("DATABASE_URL", self.RAW_AT)
        monkeypatch.setenv("TEST_DATABASE_URL", SESSION_SCRATCH)
        with pytest.raises(RuntimeError, match="DATABASE_URL is ambiguous"):
            scratch_database_url()


class TestScratchDatabaseUrl:
    def test_raises_when_both_point_at_one_project(self, monkeypatch):
        monkeypatch.setenv("DATABASE_URL", SESSION_MAIN)
        monkeypatch.setenv("TEST_DATABASE_URL", SESSION_MAIN)
        with pytest.raises(RuntimeError, match="same database"):
            scratch_database_url()

    def test_raises_across_connection_styles(self, monkeypatch):
        """The realistic mistake: the direct string pasted into the test slot."""
        monkeypatch.setenv("DATABASE_URL", SESSION_MAIN)
        monkeypatch.setenv("TEST_DATABASE_URL", DIRECT_MAIN)
        with pytest.raises(RuntimeError, match="same database"):
            scratch_database_url()

    def test_returns_the_url_for_a_separate_project(self, monkeypatch):
        monkeypatch.setenv("DATABASE_URL", SESSION_MAIN)
        monkeypatch.setenv("TEST_DATABASE_URL", SESSION_SCRATCH)
        assert scratch_database_url() == SESSION_SCRATCH

    def test_returns_the_url_when_no_main_is_configured(self, monkeypatch):
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.setenv("TEST_DATABASE_URL", SESSION_SCRATCH)
        assert scratch_database_url() == SESSION_SCRATCH

    def test_returns_none_when_configured_nowhere(self, monkeypatch, tmp_path):
        """Nothing in the environment and no .env to fall back on.

        `BACKEND_DIR` is redirected at a directory with no `.env` in it, because
        deleting the variable is not sufficient. See the next test.
        """
        import src.db

        monkeypatch.setattr(src.db, "BACKEND_DIR", tmp_path)
        monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
        monkeypatch.delenv("DATABASE_URL", raising=False)
        assert scratch_database_url() is None

    def test_deleting_the_variable_does_not_disable_the_scratch_database(
        self, monkeypatch, tmp_path
    ):
        """`unset TEST_DATABASE_URL` does not stop the database tests.

        `src.db._load_dotenv_once` re-reads `backend/.env` on every call, and
        `load_dotenv(override=False)` only declines to overwrite variables that
        are still set. Deleting one therefore lets the file repopulate it.

        Pinned because it is surprising in the dangerous direction: someone who
        unsets the variable expecting the schema to be left alone still gets a
        session that drops and rebuilds it. The protection against dropping the
        wrong schema is the ref comparison, never the absence of a variable.
        """
        env = tmp_path / ".env"
        env.write_text(f"TEST_DATABASE_URL={SESSION_SCRATCH}\n", encoding="utf-8")

        import src.db

        monkeypatch.setattr(src.db, "BACKEND_DIR", tmp_path)
        monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
        monkeypatch.delenv("DATABASE_URL", raising=False)

        # The repopulation this test asserts is an os.environ write made by
        # dotenv, not by monkeypatch, so teardown does not know to undo it. On
        # a machine where the variable was never set, delenv(raising=False)
        # records nothing, the write survives the test, and the session scoped
        # db_url fixture later hands this invented URL to any unmarked test
        # requesting a connection. That is exactly how CI went red on
        # 2026-08-16: two test_run_2b tests errored connecting to
        # postgres.uvwxyzabcdefghijklmn. Clean up dotenv's write ourselves;
        # monkeypatch still restores a pre existing value afterwards.
        try:
            assert scratch_database_url() == SESSION_SCRATCH
        finally:
            os.environ.pop("TEST_DATABASE_URL", None)
