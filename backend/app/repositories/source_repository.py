import json
from datetime import datetime, timezone

from app.db.database import connection


class SourceRepository:
    """Sources keep their id for the life of an assignment, so a citation never changes meaning between drafts."""

    def list(self, assignment_id: str) -> list[dict]:
        with connection() as db:
            rows = db.execute("SELECT data FROM sources WHERE assignment_id=? ORDER BY CAST(SUBSTR(id,2) AS INTEGER)", (assignment_id,)).fetchall()
        return [json.loads(row["data"]) for row in rows]

    def next_number(self, assignment_id: str) -> int:
        with connection() as db:
            return db.execute("SELECT COALESCE(MAX(CAST(SUBSTR(id,2) AS INTEGER)),0)+1 FROM sources WHERE assignment_id=?", (assignment_id,)).fetchone()[0]

    def save(self, assignment_id: str, sources: list[dict]) -> None:
        stamp = datetime.now(timezone.utc).isoformat()
        with connection() as db:
            db.executemany("INSERT INTO sources(assignment_id,id,data,created_at) VALUES(?,?,?,?) ON CONFLICT(assignment_id,id) DO UPDATE SET data=excluded.data",
                           [(assignment_id, item["id"], json.dumps(item, ensure_ascii=False), stamp) for item in sources])


source_repository = SourceRepository()
