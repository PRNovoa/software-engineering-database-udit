from src.database import Database
from src.entries import entry_exists


def test_entry_exists(tmp_path):
    """entry_exists() returns True for a key in the cache and False for a missing one."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("name:pablo\n", encoding="utf-8")

    with Database(db_path) as db:
        assert entry_exists("name", db) is True
        assert entry_exists("missing", db) is False
