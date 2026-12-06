# Design

How the database works and why we did it this way. Each part links to where we decided it.

## The basics

It's a key-value database saved in a text file, one entry per line:

```text
key:value
```

When the database starts we load the whole file into a Python dict, the cache. Reads come from the cache, writes go to both the file and the cache.

The file and the cache belong to the same database, so they live together in a `Database` object (#87). Each instance manages its own file (`Database.file`) and cache (`Database.cache`). The entry functions receive that object, so we don't pass the file and the cache separately.

```mermaid
flowchart LR
    W[write] --> F[(database.txt)]
    W --> C{{cache dict}}
    R[read] --> C
```

> [!NOTE]
> We use Python's dict as is. It's already a hash map and we didn't see the point in writing our own (#2). Its type is named `Cache` (`dict[str, str]`) so it's declared the same way everywhere (#137).

## Opening and closing

Use the database in a `with` block:

```python
from src.database import Database
from src.entries import create_entry, read_entry

with Database("database.txt") as db:
    create_entry("name", "alice", db)
    read_entry("name", db)  # "alice"
```

| Method             | What it does                                                                                             | Issue         |
| ------------------ | -------------------------------------------------------------------------------------------------------- | ------------- |
| `Database(path)`   | Opens the file, cleans it, opens it again and loads the cache.                                           | #31, #87, #92 |
| `Database.open()`  | The only function that opens a database file. It's also used for the temp file during compaction.        | #1            |
| `Database.close()` | Saves pending writes to disk and closes the file. Calling it on an already closed database does nothing. | #38           |

> [!NOTE]
> `Database.open()` opens the file in `a+` mode, so if it doesn't exist it gets created instead of raising.

> [!WARNING]
> Only one instance per database file is supported, and nothing blocks a second one (#110). If `start_db()` is called twice on the same file, each instance keeps its own cache and doesn't see the other's writes. The second `start_db()` also compacts and replaces the file, so on Linux/macOS the first instance keeps writing to the old file and its writes are lost, and on Windows the second instance fails to start.
The class is typed with two helpers from Python's `typing` module (#87):

| Type      | Where                                               | Why                                                                                                                                                  |
| --------- | --------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `IO[str]` | `Database.file` and the return of `Database.open()` | It's the type of a file opened in text mode, so the type says the database file holds text, not bytes.                                               |
| `Self`    | The return of `__enter__()`                         | `with Database(...) as db` gives back the same object, so `db` keeps the `Database` type. We don't have to write the class name inside its own body. |

> [!IMPORTANT]
> Leaving the `with` block closes the file, even if an exception was raised inside it. The exception still reaches the caller. If the database is created without `with`, call `Database.close()` when done.

```mermaid
flowchart LR
    A["Database(path)"] --> B[open] --> C[compact] --> D[close] --> E[open] --> F[create_cache] --> G([Database])
```

## Writing: we only append

> [!IMPORTANT]
> We never edit or delete a line in the file, we always add new ones at the end (#8). That way, if the program crashes in the middle, the old data is still there.

| Operation  | What we add to the file                                                                                                 |
| ---------- | ----------------------------------------------------------------------------------------------------------------------- |
| **Create** | `key:value`                                                                                                             |
| **Update** | The key again with the new value. The last line wins.                                                                   |
| **Delete** | `key:tombstoned`. That value is our tombstone and means the key was deleted (#3). The final value is still open in #51. |

All three go through `create_entry()`. `update_entry()` and `delete_entry()` call it to write their line, so validation and syncing to disk happen in a single place (#86).

## Cleaning the file

Since we only append, the file keeps growing with old values. `Database.compact()` fixes that (#30):

1. Read the file from top to bottom. Each line overwrites the previous value of its key, so the last value wins (#142).
2. Drop the keys whose last value is `tombstoned`.
3. Write the result into a temp file and replace the old one with it. The temp file is created with Python's `tempfile.mkstemp()` in the same folder as the database, so the replace is a single atomic step (#141).

<table>
<tr><th>Before</th><th>After</th></tr>
<tr><td>

```text
name:alice
age:20
name:bob
age:tombstoned
```

</td><td>

```text
name:bob
```

</td></tr>
</table>

Each record ends with a newline (`\n`). During compaction, an unfinished final record is ignored so the last complete values are preserved. If compaction fails, the original database stays unchanged (#68).

> [!TIP]
> This runs when the database starts (#31), not after every write, so we don't have to search the whole file each time.

## Return values and errors

> [!IMPORTANT]
> If "no" is a normal answer, return a value. If something went wrong, raise (#48).

| Function                            | Returns                                                                                                   |
| ----------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `entry_exists()`                    | `True` or `False`.                                                                                        |
| `read_entry()`                      | The value, or `None` if the key doesn't exist.                                                            |
| `update_entry()` / `delete_entry()` | `True` if they worked and `False` if the key doesn't exist, without touching the file or the cache (#43). |
| Write errors                        | Raise an exception.                                                                                       |

---

<sub>This document was written and formatted with AI help, based on our issues and discussions. The design decisions and the code are our own work.</sub>
