from unittest.mock import patch

import pytest

from src.database import Database
from src.entries import create_entry, update_entry


def test_update_existing_key(tmp_path):
    """Update an existing key: returns True."""
    db_path = tmp_path / "test_database.txt"
    with Database(db_path) as db:
        create_entry("name", "pablo", db)
        assert update_entry("name", "gonzalo", db) is True

    assert db.cache["name"] == "gonzalo"
    assert db_path.read_text(encoding="utf-8") == "name:pablo\nname:gonzalo\n"

def test_update_write_fails_keeps_cache(tmp_path):
    """If writing the update fails, the error reaches the caller and the cache is unchanged."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("name:pablo\ncity:Madrid\n", encoding="utf-8")

    with (
        Database(db_path) as db,
        patch.object(db.file, "write", side_effect=OSError("Simulated write failure")),
        pytest.raises(OSError)
        ):
        update_entry("name", "gonzalo", db)

    assert db.cache == {"name": "pablo", "city": "Madrid"}
    assert db_path.read_text(encoding="utf-8") == "name:pablo\ncity:Madrid\n"

def test_update_missing_key(tmp_path):
    """Update a missing key: returns False."""
    db_path = tmp_path / "test_database.txt"
    with Database(db_path) as db:
        create_entry("name", "pablo", db)
        assert update_entry("missing", "x", db) is False

    assert db.cache == {"name": "pablo"}
    assert db_path.read_text(encoding="utf-8") == "name:pablo\n"
