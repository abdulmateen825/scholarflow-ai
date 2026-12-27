"""Reads text out of PDF and Word files, tables included."""
import io

import pymupdf
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

MAX_TEXT = 100_000


class UnreadableFile(Exception):
    pass


def extract_text(data: bytes, suffix: str) -> str:
    try:
        if suffix == ".pdf":
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                text = "\n".join(page.get_text() for page in pdf)
        elif suffix == ".docx":
            parts = []
            for block in Document(io.BytesIO(data)).iter_inner_content():
                if isinstance(block, Paragraph):
                    parts.append(block.text)
                elif isinstance(block, Table):
                    for row in block.rows:
                        # Merged cells repeat the same cell object, so keep each one once.
                        parts.append(" | ".join(dict.fromkeys(cell.text.strip().replace("\n", " ") for cell in row.cells)))
            text = "\n".join(parts)
        else:
            raise UnreadableFile("This file type cannot be read.")
    except UnreadableFile:
        raise
    except Exception as exc:
        raise UnreadableFile("The file is damaged or protected.") from exc
    return text.replace("\x00", "").strip()[:MAX_TEXT]
