import os
from unittest.mock import Mock, call

import pytest

from src.database import Database


def test_database_close_twice_is_harmless(tmp_path):
    """Closing an already closed database does nothing."""
    with Database(tmp_path / "test_database.txt") as db:
        db.close()
        db.close()

    db.close()
    assert db.file.closed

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
