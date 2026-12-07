import tempfile
from unittest.mock import patch

import pytest

from src.database import Database
from src.entries import create_entry
from src.exceptions import CompactionError, DatabaseError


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
