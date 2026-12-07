from unittest.mock import patch

import pytest

from src.database import Database
from src.entries import create_entry, read_entry
from src.exceptions import DatabaseError


def test_database_cache_matches_file(tmp_path):
    """Database() opens a usable file and preserves entries after restarting."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("a:1\nb:2\na:3\nc:tombstoned\n", encoding="utf-8")
    db = Database(str(db_path))
    try:
        assert not db.file.closed
        lines = db_path.read_text(encoding="utf-8").splitlines()
        assert db.cache == dict(line.split(":", 1) for line in lines)
        assert db.cache == {"b": "2", "a": "3"}
        create_entry("d", "4", db)
    finally:
        db.close()

    db = Database(str(db_path))
    try:
        assert not db.file.closed
        lines = db_path.read_text(encoding="utf-8").splitlines()
        assert db.cache == dict(line.split(":", 1) for line in lines)
        assert db.cache == {"b": "2", "a": "3", "d": "4"}
    finally:
        db.close()

def test_database_creates_missing_file(tmp_path):
    """Database() creates the file if it does not exist and starts with an empty cache."""
    db_path = tmp_path / "test_database.txt"

    with Database(db_path) as db:
        assert db.cache == {}

    assert db_path.read_text(encoding="utf-8") == ""

def test_database_instances_are_independent(tmp_path):
    """Each Database instance manages its own file and cache."""
    first_path = tmp_path / "first.txt"
    second_path = tmp_path / "second.txt"

    with Database(first_path) as first, Database(second_path) as second:
        create_entry("name", "pablo", first)
        create_entry("name", "gonzalo", second)

        assert first.file is not second.file
        assert first.cache is not second.cache
        assert read_entry("name", first) == "pablo"
        assert read_entry("name", second) == "gonzalo"

    assert first_path.read_text(encoding="utf-8") == "name:pablo\n"
    assert second_path.read_text(encoding="utf-8") == "name:gonzalo\n"

def test_database_closes_file_when_compaction_fails(tmp_path):
    """Database() closes the file and propagates compaction errors."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("name:pablo\n", encoding="utf-8")
    db = Database.open(db_path)
    error = OSError("compaction failed")

    try:
        with (
            patch.object(Database, "open", return_value=db),
            patch.object(Database, "compact", side_effect=error),
            pytest.raises(OSError) as exc_info,
        ):
            Database(str(db_path))

        assert exc_info.value is error
        assert db.closed
    finally:
        db.close()

def test_database_rejects_malformed_line(tmp_path):
    """Database() raises DatabaseError when the file contains a malformed line."""
    db_path = tmp_path / "test_database.txt"

    for bad_line in ("\n", "n\n", "garbage\n", ":value\n"):
        db_path.write_text(bad_line, encoding="utf-8")

        with pytest.raises(DatabaseError, match="malformed line") as exc_info:
            Database(db_path)

        assert repr(bad_line) in str(exc_info.value)
        assert db_path.read_text(encoding="utf-8") == bad_line
