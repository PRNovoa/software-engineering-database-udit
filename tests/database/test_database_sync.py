import os
from unittest.mock import patch

from src.database import Database


def test_database_sync_flushes_and_syncs(tmp_path):
    """Database.sync() flushes pending writes to the file and calls os.fsync() on it."""
    db_path = tmp_path / "test_database.txt"

    with Database.open(db_path) as db:
        db.write("name:pablo\n")
        with patch("src.database.os.fsync", wraps=os.fsync) as sync:
            Database.sync(db)

            sync.assert_called_once_with(db.fileno())
            assert db_path.read_text(encoding="utf-8") == "name:pablo\n"
