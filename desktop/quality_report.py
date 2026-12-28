"""Local timing report. No prompt, file, tool payload or review text is printed."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def report(db, task):
    runs, start = db.execute(
        "SELECT count(*), min(started) FROM runs WHERE task=?", (task,)
    ).fetchone()
    if not runs:
        raise ValueError("No recorded runs for this task")

    def seconds(ts):
        return round((ts - start) / 1e9, 1) if ts is not None else None

    calls, failed, unknown, look = db.execute("""
        SELECT count(*), count(CASE WHEN status='failed' THEN 1 END),
               count(CASE WHEN status='unknown' THEN 1 END),
               min(CASE WHEN tool='blender.look' AND status='returned' THEN receipts.started END)
        FROM receipts JOIN runs ON receipts.run=runs.id WHERE runs.task=?
    """, (task,)).fetchone()
    mark = db.execute("""
        SELECT min(ts) FROM revisions WHERE project=? AND ts>=?
        AND trim(json_extract(body,'$.verified')) NOT IN ('','—','-', '[]')
    """, (task, start)).fetchone()[0]
    review = db.execute(
        "SELECT min(created) FROM critiques WHERE task=? AND created>=?", (task, start / 1e9)
    ).fetchone()[0]
    return dict(task=task, runs=runs, calls=calls, failed=failed, unknown=unknown,
                first_blender_look_s=seconds(look), first_verified_note_s=seconds(mark),
                first_review_request_s=seconds(review * 1e9 if review is not None else None))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("tasks", nargs="*", help="Task IDs, defaults to the latest ten")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        tasks = args.tasks or [row[0] for row in db.execute(
            "SELECT task FROM runs WHERE task<>'' GROUP BY task ORDER BY max(started) DESC LIMIT 10"
        )]
        for task in tasks:
            try:
                print(json.dumps(report(db, task)))
            except ValueError as exc:
                parser.error(str(exc))
