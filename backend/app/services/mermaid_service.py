"""Checks Mermaid code with Mermaid's own parser, run in Node."""
import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path

HELPER = Path(__file__).resolve().parents[2] / "mermaid-check"
TYPES = ("flowchart", "sequenceDiagram", "classDiagram", "erDiagram", "stateDiagram-v2", "timeline", "mindmap", "pie")
_STYLING = re.compile(r"^\s*(?:style|classDef|class\s+\S+\s+\w+\s*$|linkStyle|click|%%)", re.M)


class MermaidUnavailable(Exception):
    pass


def clean(code: str) -> str:
    return re.sub(r"^```(?:mermaid)?\s*\n|\n```\s*$", "", code.replace("\u2011", "-").replace("\u202f", " ").strip()).strip()


def _parse(code: str) -> dict:
    node = shutil.which("node")
    if not node or not (HELPER / "node_modules" / "mermaid").is_dir():
        raise MermaidUnavailable("Diagram checking is not installed. Run npm install in backend/mermaid-check.")
    try:
        done = subprocess.run([node, "check.mjs"], cwd=HELPER, input=code, capture_output=True, text=True, encoding="utf-8", timeout=30)
        return json.loads(done.stdout)
    except (subprocess.TimeoutExpired, OSError, ValueError) as exc:
        raise MermaidUnavailable("The diagram checker did not answer.") from exc


async def problem_with(code: str) -> str:
    """Empty when the code is valid, otherwise the exact reason to give back to the model."""
    first = code.split(None, 1)[0] if code.strip() else ""
    if first not in TYPES:
        return f"The first word must be one of: {', '.join(TYPES)}. It was '{first}'."
    if _STYLING.search(code) and first != "classDiagram":
        return "Remove styling, comments and click lines."
    result = await asyncio.to_thread(_parse, code)
    return "" if result["ok"] else result["error"]
