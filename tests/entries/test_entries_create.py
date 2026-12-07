import os
from multiprocessing import Process
from unittest.mock import call, patch

import pytest

from src.database import TOMBSTONE_VALUE, Database
from src.entries import (
    create_entry,
    delete_entry,
    read_entry,
    update_entry,
)
from src.exceptions import DatabaseError, InvalidEntryError


def test_set(tmp_path):
    """Create a new entry: it is stored in the cache and appended to the file."""
    db_path = tmp_path / "test_database.txt"
    with Database(db_path) as db:
        create_entry("name", "pablo", db)

    assert db.cache["name"] == "pablo"
    assert db_path.read_text(encoding="utf-8") == "name:pablo\n"

def test_set_existing_key(tmp_path):
    """Set an existing key again and verify that its value is updated."""
    with Database(tmp_path / "test_database.txt") as db:
        create_entry("name", "pablo", db)
        create_entry("name", "gonzalo", db)
    assert read_entry("name", db) == "gonzalo"

def test_different_keys(tmp_path):
    """Verify that storing different keys preserves their individual values."""
    with Database(tmp_path / "test_database.txt") as db:
        create_entry("a", "1", db)
        create_entry("b", "2", db)
    assert read_entry("a", db) == "1"
    assert read_entry("b", db) == "2"

def test_update_and_delete_write_through_create_entry(tmp_path):
    """update_entry() and delete_entry() write their records through create_entry()."""
    with Database(tmp_path / "test_database.txt") as db:
        create_entry("name", "pablo", db)

        with patch("src.entries.create_entry", wraps=create_entry) as create:
            assert update_entry("name", "gonzalo", db) is True
            assert delete_entry("name", db) is True

    assert create.mock_calls == [
        call("name", "gonzalo", db),
        call("name", TOMBSTONE_VALUE, db, allow_tombstone=True),
    ]

def write_and_exit(db_path):
    """Write an entry to the database and exit the process."""
    db = Database(db_path)
    create_entry("name", "pablo", db)
    os._exit(0)

def test_new_entry_survives_sudden_exit(tmp_path):
    """Test that a new entry survives a sudden exit of the process."""
    db_path = tmp_path / "test_database.txt"

    process = Process(target=write_and_exit, args=(db_path,))
    process.start()
    process.join()

    assert process.exitcode == 0
    assert db_path.read_text(encoding="utf-8") == "name:pablo\n"

INVALID_ENTRIES = [
    pytest.param(1, "value", id="non-string key"),
    pytest.param("key", None, id="non-string value"),
    pytest.param("", "value", id="empty key"),
    pytest.param("\ud800", "value", id="non-utf8 key"),
    pytest.param("key", "\ud800", id="non-utf8 value"),
    pytest.param("a:b", "value", id="colon in key"),
    pytest.param("a\nb", "value", id="newline in key"),
    pytest.param("a\rb", "value", id="carriage return in key"),
    pytest.param("key", "a\nb", id="newline in value"),
    pytest.param("key", "a\rb", id="carriage return in value"),
    pytest.param("key", "tombstoned", id="tombstone value"),
]

@pytest.mark.parametrize("key, value", INVALID_ENTRIES)
def test_create_invalid_entry_raises_without_side_effects(tmp_path, key, value):
    """Invalid entries raise InvalidEntryError without touching the file or the cache."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("name:pablo\n", encoding="utf-8")

    with Database(db_path) as db, pytest.raises(InvalidEntryError):
            create_entry(key, value, db)

    assert db.cache == {"name": "pablo"}
    assert db_path.read_text(encoding="utf-8") == "name:pablo\n"

@pytest.mark.parametrize("base_exception", [ValueError, DatabaseError])
def test_invalid_entry_error_is_caught_by_base_classes(tmp_path, base_exception):
    """InvalidEntryError can still be caught as ValueError and as DatabaseError."""
    with Database(tmp_path / "test_database.txt") as db, pytest.raises(base_exception) as exc_info:
            create_entry("a:b", "value", db)

    assert isinstance(exc_info.value, InvalidEntryError)
