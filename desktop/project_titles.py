"""Project labels never change the immutable task or its revision."""
from contextlib import closing
import sqlite3


def rename(path, project, title):
    title = " ".join(title.split())
    if not 1 <= len(title) <= 120:
        raise ValueError("Введите название до 120 символов")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM revisions WHERE project=?", (project,)).fetchone():
            raise ValueError("Работа не найдена")
        db.execute("CREATE TABLE IF NOT EXISTS studio_titles(project TEXT PRIMARY KEY, title TEXT)")
        db.execute("INSERT OR REPLACE INTO studio_titles VALUES (?,?)", (project, title))
    return title


def apply(path, rows):
    with closing(sqlite3.connect(path)) as db:
        overrides = {}
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_titles'").fetchone():
            overrides = dict(db.execute("SELECT project,title FROM studio_titles"))
        for r in rows:
            name = overrides.get(r["project"])
            if not name:
                row = db.execute("""SELECT json_extract(body,'$.spec.hints.title')
                    FROM revisions WHERE project=? AND rev=?""",(r["project"],r["rev"])).fetchone()
                name = row and row[0]
            if isinstance(name,str) and name.strip():
                r["title"] = name.strip()[:120]
    return rows
