from src.database import Database
from src.entries import (
    create_entry,
    delete_entry,
    entry_exists,
    read_entry,
)


def test_delete_existing_key(tmp_path):
    """Delete an existing key: returns True."""
    db_path = tmp_path / "test_database.txt"
    with Database(db_path) as db:
        create_entry("name", "pablo", db)
        assert delete_entry("name", db) is True

    assert entry_exists("name", db) is False
    assert read_entry("name", db) is None
    assert db.cache == {}
    assert db_path.read_text(encoding="utf-8") == "name:pablo\nname:tombstoned\n"

def test_delete_missing_key(tmp_path):
    """Delete a missing key: returns False."""
    db_path = tmp_path / "test_database.txt"
    with Database(db_path) as db:
        create_entry("name", "pablo", db)
        assert delete_entry("missing", db) is False

    assert db.cache == {"name": "pablo"}
    assert db_path.read_text(encoding="utf-8") == "name:pablo\n"

def test_delete_twice(tmp_path):
    """Delete the same key twice: second call returns False, only one tombstone written."""
    db_path = tmp_path / "test_database.txt"
    with Database(db_path) as db:
        create_entry("name", "pablo", db)
        assert delete_entry("name", db) is True
        assert delete_entry("name", db) is False

    assert db_path.read_text(encoding="utf-8") == "name:pablo\nname:tombstoned\n"
