"""Stores the student's document. Every replacement keeps the earlier text as a version."""
import json
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.db.database import connection
from app.documents.citations import format_sources
from app.documents.legacy import document_to_draft, draft_to_document
from app.documents.read import cited_ids, walk, word_count
from app.repositories.assignment_repository import assignment_repository
from app.repositories.source_repository import source_repository
from app.services.picture_service import is_upload

SNAPSHOT_EVERY = timedelta(minutes=10)
KEEP_VERSIONS = 40
MAX_BYTES = 12_000_000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row(assignment_id: str) -> dict | None:
    with connection() as db:
        row = db.execute("SELECT * FROM documents WHERE assignment_id=?", (assignment_id,)).fetchone()
    return {**dict(row), **{name: json.loads(row[name]) for name in ("content", "review", "notes", "outline")}} if row else None


def _add_version(db, assignment_id: str, row: dict, reason: str) -> None:
    db.execute("INSERT INTO document_versions(assignment_id,content,author,citation_style,reason,words,created_at) VALUES(?,?,?,?,?,?,?)",
               (assignment_id, json.dumps(row["content"], ensure_ascii=False), row["author"], row["citation_style"], reason, word_count(row["content"].get("content") or []), row.get("updated_at") or _now()))
    db.execute("DELETE FROM document_versions WHERE assignment_id=? AND id NOT IN (SELECT id FROM document_versions WHERE assignment_id=? ORDER BY id DESC LIMIT ?)", (assignment_id, assignment_id, KEEP_VERSIONS))


def _write(assignment_id: str, content: dict, *, reason: str = "", author: str = "", citation_style: str = "apa", review: dict | None = None, notes: list | None = None, outline: list | None = None) -> dict:
    current = _row(assignment_id)
    with connection() as db:
        if current and reason and current["content"] != content:
            _add_version(db, assignment_id, current, reason)
        db.execute("""INSERT INTO documents(assignment_id,content,author,citation_style,review,notes,outline,revision,updated_at) VALUES(?,?,?,?,?,?,?,1,?)
            ON CONFLICT(assignment_id) DO UPDATE SET content=excluded.content,author=excluded.author,citation_style=excluded.citation_style,review=excluded.review,
            notes=excluded.notes,outline=excluded.outline,revision=revision+1,updated_at=excluded.updated_at""",
                   (assignment_id, json.dumps(content, ensure_ascii=False), author, citation_style, json.dumps(review or {}, ensure_ascii=False), json.dumps(notes or [], ensure_ascii=False), json.dumps(outline or [], ensure_ascii=False), _now()))
    # Older API clients and the assignment list still read draft_json.
    sources = source_repository.list(assignment_id)
    cited = [item for item in sources if item["id"] in cited_ids(content)]
    texts = {entry["id"]: entry["text"] for entry in format_sources(cited, citation_style)}
    assignment_repository.save_draft(assignment_id, document_to_draft(content, sources, author, texts))
    return _row(assignment_id)


def load(assignment_id: str) -> dict | None:
    """The document, converting a draft from the first version of the app when it is opened."""
    row = _row(assignment_id)
    if not row:
        item = assignment_repository.get(assignment_id)
        if not item:
            raise HTTPException(404, "Assignment not found")
        if not item["draft_json"]:
            return None
        row = _convert(assignment_id, item["draft_json"], item["humanized_draft_json"])
    return public(assignment_id, row)


def _convert(assignment_id: str, draft: dict, polished: dict | None) -> dict:
    content, sources = draft_to_document(draft)
    if not source_repository.list(assignment_id):
        source_repository.save(assignment_id, sources)
    if polished:
        old, _ = draft_to_document({**polished, "references": polished.get("references") or draft.get("references") or []})
        with connection() as db:
            _add_version(db, assignment_id, {"content": old, "author": polished.get("author") or "", "citation_style": "apa"}, "Polished version from before the new editor")
    with connection() as db:
        db.execute("INSERT INTO documents(assignment_id,content,author,updated_at) VALUES(?,?,?,?)", (assignment_id, json.dumps(content, ensure_ascii=False), draft.get("author") or "", _now()))
    return _row(assignment_id)


def public(assignment_id: str, row: dict) -> dict:
    return {**{name: row[name] for name in ("content", "author", "citation_style", "review", "notes", "revision", "updated_at")}, "sources": source_repository.list(assignment_id)}


def check(content: dict) -> None:
    if content.get("type") != "doc" or not isinstance(content.get("content"), list):
        raise HTTPException(422, "This is not a valid document.")
    if len(json.dumps(content)) > MAX_BYTES:
        raise HTTPException(413, "This document is too large. Remove or shrink some pictures.")
    for node in walk(content):
        source = str((node.get("attrs") or {}).get("src") or "")
        if source and not source.startswith(("https://", "data:image/")) and not is_upload(source):
            raise HTTPException(422, "Pictures must be uploaded or come from a secure web address.")


def save(assignment_id: str, content: dict, author: str, citation_style: str, revision: int | None) -> dict:
    check(content)
    current = _row(assignment_id)
    if not current:
        load(assignment_id)
        current = _row(assignment_id)
    if current and revision is not None and revision != current["revision"]:
        raise HTTPException(409, "This draft was changed in another tab or by a new draft. Reload the page to see the latest text.")
    reason = ""
    if current:
        with connection() as db:
            last = db.execute("SELECT created_at FROM document_versions WHERE assignment_id=? AND reason='Autosave' ORDER BY id DESC LIMIT 1", (assignment_id,)).fetchone()
        if not last or datetime.now(timezone.utc) - datetime.fromisoformat(last["created_at"]) > SNAPSHOT_EVERY:
            reason = "Autosave"
    keep = {name: current[name] for name in ("review", "notes", "outline")} if current else {}
    return public(assignment_id, _write(assignment_id, content, reason=reason, author=author, citation_style=citation_style, **keep))


def replace(assignment_id: str, content: dict, reason: str, **values) -> dict:
    """Puts a new text in place of the old one and always keeps the old one as a version."""
    load(assignment_id)
    current = _row(assignment_id)
    author = values.pop("author", "") or (current["author"] if current else "")
    return public(assignment_id, _write(assignment_id, content, reason=reason, author=author, **values))


def snapshot(assignment_id: str, reason: str) -> dict:
    """Keeps the current text as a version and returns the stored row."""
    row = _row(assignment_id)
    if not row:
        raise HTTPException(409, "Save a draft first.")
    with connection() as db:
        _add_version(db, assignment_id, row, reason)
    return row


def set_review(assignment_id: str, section_id: str, issues: list[dict]) -> dict:
    """Changes the notes beside one section. The text itself is untouched, so its revision stays the same."""
    row = _row(assignment_id)
    if not row:
        raise HTTPException(404, "This draft no longer exists.")
    review = {key: value for key, value in row["review"].items() if key != section_id}
    if issues:
        review[section_id] = {**row["review"].get(section_id, {}), "issues": issues}
    with connection() as db:
        db.execute("UPDATE documents SET review=? WHERE assignment_id=?", (json.dumps(review, ensure_ascii=False), assignment_id))
    return review


def clear_notes(assignment_id: str) -> None:
    with connection() as db:
        db.execute("UPDATE documents SET notes='[]' WHERE assignment_id=?", (assignment_id,))


def polish_in_place(assignment_id: str, content: dict) -> dict:
    row = _row(assignment_id)
    return replace(assignment_id, content, "Before polishing", citation_style=row["citation_style"], **{name: row[name] for name in ("review", "notes", "outline")})


def versions(assignment_id: str) -> list[dict]:
    with connection() as db:
        return [dict(row) for row in db.execute("SELECT id,reason,words,created_at FROM document_versions WHERE assignment_id=? ORDER BY id DESC", (assignment_id,))]


def version(assignment_id: str, version_id: int) -> dict:
    with connection() as db:
        row = db.execute("SELECT * FROM document_versions WHERE assignment_id=? AND id=?", (assignment_id, version_id)).fetchone()
    if not row:
        raise HTTPException(404, "This version no longer exists.")
    return {**dict(row), "content": json.loads(row["content"])}


def restore(assignment_id: str, version_id: int) -> dict:
    old, current = version(assignment_id, version_id), _row(assignment_id)
    keep = {name: current[name] for name in ("review", "notes", "outline")} if current else {}
    return replace(assignment_id, old["content"], "Before restoring an earlier version", author=old["author"], citation_style=old["citation_style"], **keep)
