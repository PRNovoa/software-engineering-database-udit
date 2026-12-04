import os
import re

DEFAULT_MAX_SIZE = 1024 * 1024  # 1 MB
SEGMENT_PATTERN = re.compile(r"^segment-(\d{6})(?:-(\d{6}))?\.log$")


def segment_name(number: int) -> str:
    """Return the file name of a single segment, e.g. segment-000001.log."""
    return f"segment-{number:06d}.log"

def first_segment_number(name: str) -> int | None:
    """Return the first number of a segment file name, or None if it isn't one."""
    match = SEGMENT_PATTERN.match(name)
    if match is None:
        return None
    return int(match.group(1))

def last_segment_number(name: str) -> int | None:
    """Return the last number of a segment file name (the same as the first for a single segment), or None if it isn't one."""
    match = SEGMENT_PATTERN.match(name)
    if match is None:
        return None
    return int(match.group(2) or match.group(1))

def list_segments(directory: str | os.PathLike[str]) -> list[str]:
    """Return the segment file names in the directory, sorted by number."""
    numbers: dict[str, int] = {}
    for name in os.listdir(directory):
        first = first_segment_number(name)
        if first is not None:
            numbers[name] = first
    return sorted(numbers, key=lambda name: numbers[name])

def truncate_incomplete_line(path: str | os.PathLike[str]) -> None:
    """Cut everything after the last newline, so a write cut by a crash is dropped."""
    with open(path, "r+b") as segment:
        data = segment.read()
        end = data.rfind(b"\n") + 1
        if end != len(data):
            segment.truncate(end)
            segment.flush()
            os.fsync(segment.fileno())
            
class SegmentedLog:
    """Append-only log split into segments. It behaves like a file, so it can be used as Database.file."""
    
    def __init__(self, directory: str | os.PathLike[str], max_size: int = DEFAULT_MAX_SIZE):
        self.directory = directory
        self.max_size = max_size
        os.makedirs(directory, exist_ok=True)

        segments = list_segments(directory)
        if not segments:
            self.number = 1
        else:
            first = first_segment_number(segments[-1])
            last = last_segment_number(segments[-1])
            assert first is not None and last is not None  # list_segments() only returns valid names
            if first != last:
                self.number = last + 1
            else:
                self.number = last
                truncate_incomplete_line(self._path())

        self._open()
        if self.size >= self.max_size:
            self._rotate()
        
    def _path(self) -> str:
        """Path of the active segment."""
        return os.path.join(self.directory, segment_name(self.number))
    
    def _open(self) -> None:
        """Open the active segment for appending and read its current size."""
        self._file = open(self._path(), "ab")
        self.size = self._file.tell()
    
    def _rotate(self) -> None:
        """Close the active segment and start the next one."""
        self.flush()
        os.fsync(self._file.fileno())
        self._file.close()
        self.number += 1
        self._open()
        
    def write(self, text: str) -> int:
        """Append a record, moving to a new segment first if it would not fit."""
        data = text.encode("utf-8")
        if self.size > 0 and self.size + len(data) > self.max_size:
            self._rotate()
        self._file.write(data)
        self.size += len(data)
        return len(text)
    
    def flush(self) -> None:
        """Flush the active segment."""
        self._file.flush()

    def fileno(self) -> int:
        """File descriptor of the active segment, used by db_sync() for fsync."""
        return self._file.fileno()

    def close(self) -> None:
        """Close the active segment."""
        self._file.close()

    @property
    def closed(self) -> bool:
        """Whether the active segment is closed, used by close_db()."""
        return self._file.closed