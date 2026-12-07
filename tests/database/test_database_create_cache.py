from src.database import Database


def test_database_create_cache_rewinds_and_preserves_values(tmp_path):
    """Database.create_cache() rewinds and preserves empty and Unicode values."""
    db_path = tmp_path / "test_database.txt"
    db_path.write_text("empty:\nciudad:Aragón\n", encoding="utf-8")

    with Database(db_path) as db:
        db.file.seek(0)
        db.file.readline()
        cache = db.create_cache()

    assert cache == {"empty": "", "ciudad": "Aragón"}
