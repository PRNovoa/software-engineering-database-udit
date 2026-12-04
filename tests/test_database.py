import os
import tempfile
from unittest.mock import Mock, call, patch

import pytest

from src.database import Database
from src.entries import create_entry, read_entry
from src.exceptions import CompactionError, DatabaseError


def test_database_open_accepts_path(tmp_path):
    """Database.open() accepts a filesystem path and writes to that file."""
    db_path = tmp_path / "test_database.txt"

    with Database.open(db_path, "w") as db:
        db.write("name:pablo\n")

    assert db_path.read_text(encoding="utf-8") == "name:pablo\n"

def test_database_open_accepts_file_descriptor(tmp_path):
    """Database.open() accepts an already open file descriptor and writes through it."""
    db_path = tmp_path / "test_database.txt"
    file_descriptor = os.open(
        db_path,
        os.O_CREAT | os.O_WRONLY,
        0o600,
    )

    with Database.open(file_descriptor, "w") as db:
        db.write("name:pablo\n")

    assert db_path.read_text(encoding="utf-8") == "name:pablo\n"

def _compact(tmp_path, content):
    """Write raw content to the db file, start the database (which compacts it) and return the path."""
    db_path = tmp_path / "test_database.tmp"
    db_path.write_text(content, encoding="utf-8")
    with Database(str(db_path)):
        pass
    return db_path

COMPACTION_TESTS = [
    pytest.param("name:pablo\nname:gonzalo\nname:ivan\nname:carlos\n", "name:carlos\n", id="keeps last value"),
    pytest.param("name:pablo\nname:tombstoned\n", "", id="removes deleted key"),
    pytest.param("name:pablo\nname:tombstoned\nname:gonzalo\n", "name:gonzalo\n", id="keeps recreated key"),
    pytest.param("a:1\nb:2\nc:3\nb:tombstoned\n", "a:1\nc:3\n", id="keeps untouched keys in order"),
    pytest.param("name:pablo\nage:30\nname:gonzalo\n", "name:gonzalo\nage:30\n", id="keeps keys in first write order"),
    pytest.param("", "", id="empty file"),
    pytest.param("name:pablo\nname:gonzalo", "name:pablo\n", id="ignores incomplete final record"),
]

@pytest.mark.parametrize("content,expected", COMPACTION_TESTS)
def test_compact(tmp_path, content, expected):
    """Compacting the file leaves only the latest live value of each key."""
    db_path = _compact(tmp_path, content)
    assert db_path.read_text(encoding="utf-8") == expected

def test_database_compact_on_open_database(tmp_path):
    """Database.compact() can be called on an open database and closes its file, like before."""
    db_path = tmp_path / "test_database.txt"
    db = Database(db_path)
    create_entry("name", "pablo", db)
    create_entry("name", "gonzalo", db)

    db.compact()

    assert db.file.closed
    assert db_path.read_text(encoding="utf-8") == "name:gonzalo\n"

def test_compact_removes_tmp_file(tmp_path):
    """The randomized temporary file does not stay behind after compacting."""
    db_path = _compact(tmp_path, "name:pablo\nname:gonzalo\n")
    assert list(tmp_path.glob(f"{db_path.name}.*.tmp")) == []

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

def test_database_with_block_closes_file(tmp_path):
    """with Database(path) as db gives back the database and closes the file when leaving the block."""
    database = Database(tmp_path / "test_database.txt")

    with database as db:
        assert db is database
        assert not db.file.closed

    assert db.file.closed

def test_database_with_block_closes_file_on_exception(tmp_path):
    """The file is closed when an exception leaves the with block, and the exception reaches the caller."""
    error = RuntimeError("something failed")
    db = Database(tmp_path / "test_database.txt")

    with pytest.raises(RuntimeError) as exc_info, db:
        raise error

    assert exc_info.value is error
    assert db.file.closed

def test_database_close_twice_is_harmless(tmp_path):
    """Closing an already closed database does nothing."""
    with Database(tmp_path / "test_database.txt") as db:
        db.close()
        db.close()

    db.close()
    assert db.file.closed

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

def test_database_sync_flushes_and_syncs(tmp_path):
    """Database.sync() flushes pending writes to the file and calls os.fsync() on it."""
    db_path = tmp_path / "test_database.txt"

    with Database.open(db_path) as db:
        db.write("name:pablo\n")
        with patch("src.database.os.fsync", wraps=os.fsync) as sync:
            Database.sync(db)

            sync.assert_called_once_with(db.fileno())
            assert db_path.read_text(encoding="utf-8") == "name:pablo\n"

def test_database_failed_compaction_preserves_database(tmp_path):
    """If compaction fails, the original database is unchanged and no temporary file is left behind."""
    db_path = tmp_path / "test_database.tmp"
    original = "name:pablo\nname:new\nage:30\nage:tombstoned\n"
    db_path.write_text(original, encoding="utf-8")

    with patch("src.database.os.fsync", side_effect=OSError("sync failed")), pytest.raises(OSError, match="sync failed"):
            Database(db_path)

    assert db_path.read_text(encoding="utf-8") == original
    assert list(tmp_path.glob("test_database.tmp.*.tmp")) == []

def test_database_compact_raises_when_no_tmp_name_is_available(tmp_path):
    """If tempfile cannot find a free temporary file name, compaction raises CompactionError
    and the original database file is left unchanged.
    """
    content = "name:pablo\nname:gonzalo\nother:tombstoned\n"
    db_path = tmp_path / "test_database.tmp"
    db_path.write_text(content, encoding="utf-8")
    error = FileExistsError("No usable temporary file name found")

    with patch("src.database.tempfile.mkstemp", side_effect=error), pytest.raises(CompactionError) as exc_info:
            Database(str(db_path))

    assert isinstance(exc_info.value, DatabaseError)
    assert exc_info.value.__cause__ is error
    assert db_path.read_text(encoding="utf-8") == content
    assert list(tmp_path.glob("test_database.tmp.*.tmp")) == []

def test_database_compact_creates_tmp_file_next_to_database(tmp_path):
    """The temporary file is created with tempfile in the database's directory, so os.replace() stays on the same filesystem."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("name:pablo\nname:gonzalo\n", encoding="utf-8")

    with patch("src.database.tempfile.mkstemp", wraps=tempfile.mkstemp) as mkstemp, Database(db_path):
            pass

    mkstemp.assert_called_once_with(
        prefix="test_database.txt.",
        suffix=".tmp",
        dir=str(tmp_path),
    )
    assert db_path.read_text(encoding="utf-8") == "name:gonzalo\n"

def _database_with_mock_file(tmp_path, file: Mock) -> Database:
    """Start a real database, then swap its file for a Mock to check how Database.close() uses it."""
    db = Database(tmp_path / "test_database.txt")
    db.file.close()
    db.file = file
    return db

def test_database_close_flushes_then_syncs_then_closes(tmp_path, monkeypatch):
    """Database.close() flushes, then fsyncs and finally closes the file."""
    file = Mock(closed=False)
    db = _database_with_mock_file(tmp_path, file)
    monkeypatch.setattr(os, "fsync", file.fsync)

    db.close()

    assert file.mock_calls == [
        call.flush(),
        call.fileno(),
        call.fsync(file.fileno.return_value),
        call.close(),
    ]

def test_database_close_closes_when_flush_fails(tmp_path, monkeypatch):
    """If flush() fails, the error reaches the caller and the file is still closed."""
    file = Mock(closed=False)
    file.flush.side_effect = OSError("flush failed")
    db = _database_with_mock_file(tmp_path, file)
    monkeypatch.setattr(os, "fsync", file.fsync)

    with pytest.raises(OSError, match="flush failed"):
        db.close()

    file.fsync.assert_not_called()
    file.close.assert_called_once()

def test_database_close_closes_when_fsync_fails(tmp_path, monkeypatch):
    """If os.fsync() fails, the error reaches the caller and the file is still closed."""
    file = Mock(closed=False)
    file.fsync.side_effect = OSError("fsync failed")
    db = _database_with_mock_file(tmp_path, file)
    monkeypatch.setattr(os, "fsync", file.fsync)

    with pytest.raises(OSError, match="fsync failed"):
        db.close()

    file.close.assert_called_once()

def test_database_open_preserves_contents_and_appends(tmp_path):
    """Database.open() preserves existing contents and appends new data."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("name:pablo\n", encoding="utf-8")

    with Database.open(db_path) as db:
        db.write("city:Madrid\n")
        db.seek(0)
        db.write("age:25\n")

    assert db_path.read_text(encoding="utf-8") == "name:pablo\ncity:Madrid\nage:25\n"

def test_database_create_cache_rewinds_and_preserves_values(tmp_path):
    """Database.create_cache() rewinds and preserves empty and Unicode values."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("empty:\nciudad:Aragón\n", encoding="utf-8")

    with Database(db_path) as db:
        db.file.seek(0)
        db.file.readline()
        cache = db.create_cache()

    assert cache == {"empty": "", "ciudad": "Aragón"}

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
