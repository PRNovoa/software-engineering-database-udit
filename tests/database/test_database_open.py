import os

from src.database import Database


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

def test_database_open_preserves_contents_and_appends(tmp_path):
    """Database.open() preserves existing contents and appends new data."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("name:pablo\n", encoding="utf-8")

    with Database.open(db_path) as db:
        db.write("city:Madrid\n")
        db.seek(0)
        db.write("age:25\n")

    assert db_path.read_text(encoding="utf-8") == "name:pablo\ncity:Madrid\nage:25\n"
