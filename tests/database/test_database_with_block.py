import pytest

from src.database import Database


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
