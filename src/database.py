import os
import tempfile
from typing import IO, Self

from src.exceptions import CompactionError, DatabaseError

TOMBSTONE_VALUE = "tombstoned"

type Cache = dict[str, str]

def load_entries(lines: list[str]) -> Cache:
    """ Read the lines from first to last and keep the last value of each key. """
    entries: Cache = {}
    for line in lines:
        parts = line.rstrip("\n").split(":", 1)
        if len(parts) != 2 or not parts[0]:
            raise DatabaseError(f"malformed line: {line!r}")
        key, value = parts
        if value == TOMBSTONE_VALUE:
            entries.pop(key, None)
        else:
            entries[key] = value
    return entries

class Database:
    """ Manage a database file and its cache. """

    file: IO[str]
    cache: Cache

    def __init__(self, db_path: str | os.PathLike[str]) -> None:
        """ Start the database by opening the file, compacting it and creating a cache. """
        self.file = self.open_db(db_path)
        try:
            self.compact_db()
        finally:
            self.file.close()

        self.file = self.open_db(db_path)
        try:
            self.cache = self.create_cache()
        except BaseException:
            self.file.close()
            raise

    def __enter__(self) -> Self:
        """ Return the database so it can be used in a with block. """
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        """ Close the database when leaving the with block, even if an exception was raised. """
        self.close_db()

    @staticmethod
    def open_db(db_path: str | os.PathLike[str] | int, mode="a+") -> IO[str]:
        """ Open the database file with the specified mode. """
        return open(db_path, mode, encoding="utf-8")

    def create_cache(self) -> Cache:
        """ Create a cache from the database file. """
        self.file.seek(0)
        return load_entries(self.file.readlines())

    def close_db(self) -> None:
        """ Close the database file. """
        if self.file.closed:
            return

        try:
            self.db_sync(self.file)
        finally:
            self.file.close()

    def compact_db(self) -> None:
        """ Compact the database file by removing tombstoned entries. """
        temp_path: str = ""
        temp_fd: int | None = None

        self.file.seek(0)
        lines = self.file.readlines()

        if lines and not lines[-1].endswith("\n"):
            lines.pop()

        try:
            temp_fd, temp_path = tempfile.mkstemp(
                prefix=f"{os.path.basename(self.file.name)}.",
                suffix=".tmp",
                dir=os.path.dirname(os.path.abspath(self.file.name)),
            )
        except OSError as error:
            raise CompactionError(f"Failed to create a temporary file for compaction: {error}") from error

        try:
            with self.open_db(temp_fd, "w") as db_temp:
                temp_fd = None

                for key, value in load_entries(lines).items():
                    db_temp.write(f"{key}:{value}\n")

                self.db_sync(db_temp)

            self.file.close()
            os.replace(temp_path, self.file.name)

        finally:
            if temp_fd is not None:
                os.close(temp_fd)

            if os.path.exists(temp_path):
                os.unlink(temp_path)

    @staticmethod
    def db_sync(db) -> None:
        """ Flush and sync the database file. """
        db.flush()
        os.fsync(db.fileno())
