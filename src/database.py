import os
import tempfile

from src.exceptions import CompactionError

TOMBSTONE_VALUE = "tombstoned"

def open_db(db_path: str | os.PathLike[str] | int, mode="a+"):
    """ Open the database file with the specified mode. """
    return open(db_path, mode, encoding="utf-8")

def load_entries(lines: list[str]) -> dict[str, str]:
    """ Read the lines from first to last and keep the last value of each key. """
    entries = {}
    for line in lines:
        key, value = line.rstrip("\n").split(":", 1)
        if value == TOMBSTONE_VALUE:
            entries.pop(key, None)
        else:
            entries[key] = value
    return entries

def create_cache(db) -> dict[str, str]:
    """ Create a cache from the database file. """
    db.seek(0)
    cache = load_entries(db.readlines())
    return cache

def start_db(db_path: str | os.PathLike[str] | int) -> tuple:
    """ Start the database by opening the file and creating a cache. Returns a tuple of (db, cache). """
    db = open_db(db_path)
    try:
        compact_db(db)
    finally:
        db.close()

    db = open_db(db_path)
    try:
        cache = create_cache(db)
    except BaseException: 
        db.close()
        raise

    return db, cache

def close_db(db) -> None:
    """ Close the database file. """
    if db.closed:
        return
    
    try:
        db_sync(db)
    finally: 
        db.close()

def compact_db(db) -> None:
    """ Compact the database file by removing tombstoned entries. """
    temp_path: str = ""
    temp_fd: int | None = None

    db.seek(0)
    lines = db.readlines()
    
    if lines and not lines[-1].endswith("\n"):
        lines.pop()

    try:
        temp_fd, temp_path = tempfile.mkstemp(
            dir=os.path.dirname(db.name),
            prefix=f"{os.path.basename(db.name)}.",
            suffix=".tmp",
        )
    except OSError as error:
        raise CompactionError(f"Failed to create a temporary file for compaction: {error}") from error

    try:
        with open_db(temp_fd, "w") as db_temp:
            temp_fd = None

            for key, value in load_entries(lines).items():
                db_temp.write(f"{key}:{value}\n")

            db_sync(db_temp)

        db.close()
        os.replace(temp_path, db.name)

    finally:
        if temp_fd is not None:
            os.close(temp_fd)

        if os.path.exists(temp_path):
            os.unlink(temp_path)

def db_sync(db) -> None:
    """ Flush and sync the database file. """
    db.flush()
    os.fsync(db.fileno())