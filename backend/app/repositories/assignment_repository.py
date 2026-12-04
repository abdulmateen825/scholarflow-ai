import json
from app.db.database import connection


class AssignmentRepository:
    def list(self) -> list[dict]:
        with connection() as db:
            rows = db.execute("SELECT * FROM assignments ORDER BY created_at DESC").fetchall()
        return [self._deserialize(row) for row in rows]

    def get(self, identifier: str) -> dict | None:
        with connection() as db:
            row = db.execute("SELECT * FROM assignments WHERE id = ?", (identifier,)).fetchone()
        return self._deserialize(row) if row else None

    def create(self, item: dict) -> dict:
        with connection() as db:
            db.execute("""INSERT INTO assignments(id,title,description,course,due_date,status,created_at,attachment_names,extracted_text)
            VALUES(:id,:title,:description,:course,:due_date,:status,:created_at,:attachment_names,:extracted_text)""",
            {**item, "attachment_names": json.dumps(item["attachment_names"], ensure_ascii=False)})
        return item

    def update_documents(self, identifier: str, names: list[str], extracted_text: str) -> bool:
        with connection() as db:
            cursor = db.execute("UPDATE assignments SET attachment_names = ?, extracted_text = ? WHERE id = ?",
                (json.dumps(names, ensure_ascii=False), extracted_text, identifier))
        return cursor.rowcount > 0

    def save_draft(self, identifier: str, draft: dict) -> bool:
        with connection() as db:
            cursor = db.execute("UPDATE assignments SET draft_json=? WHERE id=?", (json.dumps(draft, ensure_ascii=False), identifier))
        return cursor.rowcount > 0

    def save_humanized_draft(self, identifier: str, draft: dict) -> bool:
        with connection() as db:
            cursor = db.execute("UPDATE assignments SET humanized_draft_json=? WHERE id=?", (json.dumps(draft, ensure_ascii=False), identifier))
        return cursor.rowcount > 0

    def save_analysis(self, identifier: str, summary: str, requirements: list[str], outline: list[dict]) -> bool:
        with connection() as db:
            cursor = db.execute(
                "UPDATE assignments SET analysis_summary=?,analysis_requirements=?,analysis_outline=? WHERE id=?",
                (summary, json.dumps(requirements, ensure_ascii=False), json.dumps(outline, ensure_ascii=False), identifier),
            )
        return cursor.rowcount > 0

    def set_status(self, identifier: str, status: str) -> bool:
        with connection() as db:
            return db.execute("UPDATE assignments SET status=? WHERE id=?", (status, identifier)).rowcount > 0

    def delete(self, identifier: str) -> bool:
        with connection() as db:
            return db.execute("DELETE FROM assignments WHERE id=?", (identifier,)).rowcount > 0

    def upsert_classroom(self, item: dict) -> bool:
        with connection() as db:
            found = db.execute("SELECT id,attachment_names,extracted_text FROM assignments WHERE external_id=?", (item["external_id"],)).fetchone()
            if found:
                try:
                    existing_names = json.loads(found["attachment_names"] or "[]")
                except (TypeError, ValueError):
                    existing_names = []
                names = list(dict.fromkeys([*existing_names, *item.get("attachment_names", [])]))
                extracted = list(dict.fromkeys(filter(None, [found["extracted_text"], item.get("extracted_text", "")])))
                db.execute("UPDATE assignments SET title=?,description=?,course=?,due_date=?,attachment_names=?,extracted_text=?,classroom_course_id=?,classroom_coursework_id=?,classroom_link=? WHERE external_id=?", (item["title"],item["description"],item["course"],item["due_date"],json.dumps(names, ensure_ascii=False),"\n".join(extracted),item.get("classroom_course_id"),item.get("classroom_coursework_id", item["external_id"]),item.get("classroom_link"),item["external_id"]))
                return False
            db.execute("""INSERT INTO assignments(id,title,description,course,due_date,status,created_at,attachment_names,extracted_text,external_id,classroom_course_id,classroom_coursework_id,classroom_link)
            VALUES(:id,:title,:description,:course,:due_date,:status,:created_at,:attachment_names,:extracted_text,:external_id,:classroom_course_id,:classroom_coursework_id,:classroom_link)""", {
                **item, "attachment_names":json.dumps(item.get("attachment_names", []), ensure_ascii=False),
                "extracted_text":item.get("extracted_text", ""),
                "classroom_course_id":item.get("classroom_course_id"),
                "classroom_coursework_id":item.get("classroom_coursework_id", item["external_id"]),
                "classroom_link":item.get("classroom_link"),
            })
            return True

    @staticmethod
    def _deserialize(row) -> dict:
        item = dict(row)
        item["attachment_names"] = json.loads(item["attachment_names"])
        item["draft_json"] = json.loads(item["draft_json"]) if item.get("draft_json") else None
        item["humanized_draft_json"] = json.loads(item["humanized_draft_json"]) if item.get("humanized_draft_json") else None
        item["analysis_requirements"] = json.loads(item["analysis_requirements"]) if item.get("analysis_requirements") else []
        item["analysis_outline"] = json.loads(item["analysis_outline"]) if item.get("analysis_outline") else []
        return item


assignment_repository = AssignmentRepository()
