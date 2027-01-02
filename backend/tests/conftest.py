"""
Pytest fixtures shared by all tests.

Points the app at a throwaway SQLite file (not the dev/prod Postgres) before
any app module is imported, so tests never touch real data. This has to run
before `app.db` is imported anywhere, which is why it lives in conftest.py —
pytest loads conftest.py before collecting test modules.
"""

import os

for _k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET", "SHOPIFY_SHOP", "SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET"):  # tests never touch a real shop
    os.environ.pop(_k, None)
import tempfile
import pytest

_tmp_db_fd, _tmp_db_path = tempfile.mkstemp(suffix=".db")
os.close(_tmp_db_fd)
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp_db_path}"  # TEST_DATABASE_URL: an empty Postgres database


@pytest.fixture(scope="session", autouse=True)
def seeded_database():
    from app.seed import seed

    seed()
    yield
    os.remove(_tmp_db_path)
