from src.database import Database
from src.entries import read_entry


def test_get(tmp_path):
    """Read an existing key: returns its value from the cache."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("name:pablo\n", encoding="utf-8")
    with Database(db_path) as db:
        assert read_entry("name", db) == "pablo"

def test_get_missing_key(tmp_path):
    """Verify that get() returns None for a missing key."""
    with Database(tmp_path / "test_database.txt") as db:
        assert read_entry("missing", db) is None
