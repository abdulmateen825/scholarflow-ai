import json
from datetime import datetime, timezone
from uuid import uuid4

from app.db.database import connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RunRepository:
    def create(self, assignment_id: str, prompt: str, citation_style: str) -> dict:
        run_id = uuid4().hex
        with connection() as db:
            db.execute("INSERT INTO runs(id,assignment_id,status,prompt,citation_style,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                       (run_id, assignment_id, "running", prompt, citation_style, _now(), _now()))
        return self.get(run_id)

    def get(self, run_id: str) -> dict | None:
        with connection() as db:
            return self._read(db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone())

    def latest(self, assignment_id: str) -> dict | None:
        with connection() as db:
            return self._read(db.execute("SELECT * FROM runs WHERE assignment_id=? ORDER BY created_at DESC LIMIT 1", (assignment_id,)).fetchone())

    def update(self, run_id: str, **values) -> None:
        for name in ("progress", "result"):
            if name in values:
                values[name] = json.dumps(values[name], ensure_ascii=False)
        values["updated_at"] = _now()
        with connection() as db:
            db.execute(f"UPDATE runs SET {','.join(f'{name}=?' for name in values)} WHERE id=?", (*values.values(), run_id))

    def fail_interrupted(self) -> None:
        """Runs live in this process, so any that were going when it stopped can only be resumed."""
        with connection() as db:
            db.execute("UPDATE runs SET status='failed', error=? WHERE status='running'", ("The server stopped while this draft was being written.",))

    def count_calls(self, run_id: str) -> int:
        with connection() as db:
            return db.execute("SELECT COUNT(*) FROM llm_usage WHERE run_id=? AND outcome='ok'", (run_id,)).fetchone()[0]

    def log_usage(self, run_id: str, step: str, provider: str, model: str, prompt_tokens: int, completion_tokens: int, outcome: str) -> None:
        with connection() as db:
            db.execute("INSERT INTO llm_usage(run_id,step,provider,model,prompt_tokens,completion_tokens,outcome,created_at) VALUES(?,?,?,?,?,?,?,?)",
                       (run_id, step, provider, model, prompt_tokens, completion_tokens, outcome, _now()))

    def usage(self, run_id: str) -> dict:
        with connection() as db:
            row = db.execute("SELECT COUNT(*) calls, COALESCE(SUM(prompt_tokens),0) prompt_tokens, COALESCE(SUM(completion_tokens),0) completion_tokens FROM llm_usage WHERE run_id=? AND outcome='ok'", (run_id,)).fetchone()
        return dict(row)

    @staticmethod
    def _read(row) -> dict | None:
        if not row:
            return None
        item = dict(row)
        item["progress"] = json.loads(item["progress"] or "{}")
        item["result"] = json.loads(item["result"]) if item["result"] else None
        return item


run_repository = RunRepository()
