import json
import re
from typing import Any

from app.agents.state import AssignmentAnalysis, AssignmentDraftOutput, HumanizedDraftOutput
from app.agents.tools import (
    TOOLS,
    deduplicate_sources,
    generate_architecture_diagram,
    tavily_academic_search,
)
from app.core.config import settings
from app.agents.llm import invoke_groq_safe
from fastapi import HTTPException
from app.integrations.google_http import google_client

_GROQ_SYSTEM_PROMPT = "You are ScholarFlow AI. Follow the requested academic task, preserve evidence, and return only the requested structured output."


def _as_payload(value: Any) -> dict:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, dict):
        return value
    return {}


def _stage(state: dict, message: str, **values) -> dict:
    return {**values, "stage_logs": [*state.get("stage_logs", []), message]}


def _has_terminal_punctuation(text: str) -> bool:
    candidate = text.rstrip()
    while candidate.endswith(("\"", "'", ")", "\u201d", "\u2019")):
        candidate = candidate[:-1].rstrip()
    return candidate.endswith((".", "!", "?", "]"))


def _assignment_context(state: dict) -> str:
    return "\n\n".join(
        part for part in (
            f"Title: {state.get('assignment_title', '')}",
            f"Course: {state.get('course_name', '')}",
            f"Instructions:\n{state.get('instructions', '')}",
            f"Attached material:\n{state.get('attachments_text', '')}",
        ) if part.strip()
    )


def _topic_heading(state: dict) -> str:
    title = re.sub(r"\s+", " ", str(state.get("assignment_title") or "the assigned topic")).strip()
    return title[:80].rstrip(" .:;") or "the assigned topic"


def _make_outline(state: dict, target_words: int = 600, requirements: list[str] | None = None) -> list[dict]:
    focus = next((str(item).strip() for item in requirements or [] if str(item).strip()), "Evidence and rubric alignment")
    headings = [
        "Introduction and Scope",
        "Core Concepts and System Model",
        f"Rubric Focus: {focus[:70]}",
        "Comparative Evidence and Evaluation",
        "Fault Tolerance and Operational Trade-offs",
        "Conclusion and Recommendations",
    ]
    count = min(6, max(5, len(state.get("outline", []))))
    per_section = max(60, target_words // count)
    selected = headings if count == 6 else headings[:3] + headings[4:]
    return [{"heading": heading, "target_word_count": per_section} for heading in selected]


def _normalized_outline(state: dict, outline: list[dict], requirements: list[str], target_words: int = 600) -> list[dict]:
    generic = {"analysis", "body", "main body", "discussion", "conclusion"}
    title = _topic_heading(state).casefold()
    headings = []
    for item in outline:
        if not isinstance(item, dict):
            continue
        heading = re.sub(r"\s+", " ", str(item.get("heading", ""))).strip()
        if ":" in heading and title and title in heading.casefold():
            heading = heading.split(":", 1)[0].strip()
        headings.append(heading)
    has_intro = any(heading.lower().startswith("introduction") for heading in headings)
    has_conclusion = any(heading.lower().startswith(("conclusion", "recommendation", "summary")) for heading in headings)
    if len(headings) < 5 or len(headings) > 6 or any(heading.lower() in generic for heading in headings) or not has_intro or not has_conclusion:
        return _make_outline({**state, "outline": outline}, target_words, requirements)
    per_section = max(60, target_words // len(headings))
    normalized = []
    for index, item in enumerate(outline[:6]):
        normalized.append({
            **item,
            "heading": headings[index],
            "target_word_count": int(item.get("target_word_count") or per_section),
        })
    return normalized


def _research_exemptions(instructions: str) -> tuple[bool, bool]:
    no_external = bool(re.search(r"\b(?:use|include|cite)?\s*no external sources\b", instructions, re.I))
    pure_reflection = bool(re.search(r"\b(?:pure|personal) reflection only\b", instructions, re.I))
    return no_external or pure_reflection, pure_reflection


async def analyze_assignment_node(state: dict) -> dict:
    prompt = (
        "Analyze these academic assignment instructions. Extract rubric requirements and create 5 or 6 concise "
        "descriptive, topic-specific, rubric-aligned section headings, including a focused introduction and conclusion. "
        "Do not append the assignment title after a colon in headings. Never collapse the body into a generic 'Analysis' section. Assign each section a target_word_count. "
        "By default request academic research and at least one useful chart or architecture diagram. Set research false "
        "only when the prompt explicitly says no external sources or pure reflection only; set charts false only for "
        "pure reflection or when visuals are explicitly prohibited.\n\n" + _assignment_context(state)
    )
    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        result = await invoke_groq_safe(lambda llm: llm.with_structured_output(AssignmentAnalysis).ainvoke([SystemMessage(content=_GROQ_SYSTEM_PROMPT), HumanMessage(content=prompt)]), max_tokens=3500)
        data = _as_payload(result)
        requirements = data.get("requirements", [])
        no_research, pure_reflection = _research_exemptions(state.get("instructions", ""))
        outline = _normalized_outline(state, data.get("outline", []), requirements)
        return _stage(
            state, "Assignment analyzed.", summary=data.get("summary", ""),
            requirements=requirements,
            needs_external_research=False if no_research else True,
            needs_charts=False if pure_reflection else True,
            outline=outline, configured=True,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        # A deterministic fallback keeps local development and no-key operation useful.
        instructions = state.get("instructions", "")
        words = re.findall(r"(?:at least|minimum(?: of)?)\s+(\d+)\s+words", instructions, re.I)
        word_target = int(words[0]) if words else 500
        no_research, pure_reflection = _research_exemptions(instructions)
        return _stage(
            state, f"Assignment analyzed with local fallback ({exc.__class__.__name__}).",
            summary=(instructions or state.get("assignment_title", "Assignment"))[:500],
            requirements=[line.strip(" -*\t") for line in instructions.splitlines() if line.strip()][:20],
            needs_external_research=not no_research, needs_charts=not pure_reflection,
            configured=bool(settings.groq_api_key),
            outline=_make_outline(state, word_target),
        )


async def research_and_tools_agent_node(state: dict) -> dict:
    if not state.get("needs_external_research") and not state.get("needs_charts"):
        return _stage(state, "External research and visuals were not needed.")
    if int(state.get("tool_iterations", 0)) >= 1:
        return await _deterministic_tool_fallback(state, "Reached the three tool-turn limit.")
    try:
        from langchain_core.messages import HumanMessage

        from langchain_core.messages import SystemMessage
        message = await invoke_groq_safe(lambda llm: llm.bind_tools(TOOLS).ainvoke([
            SystemMessage(content=_GROQ_SYSTEM_PROMPT),
            *state.get("messages", []),
            HumanMessage(content=(
                f"Assignment: {_assignment_context(state)}\nAnalysis: {state.get('summary', '')}\n"
                f"Requirements: {state.get('requirements', [])}\n"
                "Academic references and at least one figure are expected unless the assignment explicitly exempts them. "
                "Use academic/official sources. Never invent quantitative data; use an architecture diagram when no "
                "supported quantitative comparison is available."
            )),
        ]), max_tokens=3500)
        if int(state.get("tavily_search_count", 0)):
            message.tool_calls = [call for call in getattr(message, "tool_calls", []) if call.get("name") != "tavily_academic_search"]
        else:
            tavily_calls = [call for call in getattr(message, "tool_calls", []) if call.get("name") == "tavily_academic_search"]
            if len(tavily_calls) > 1:
                keep = tavily_calls[0].get("id")
                message.tool_calls = [call for call in message.tool_calls if call.get("name") != "tavily_academic_search" or call.get("id") == keep]
        updated = {**state, "tool_iterations": int(state.get("tool_iterations", 0)) + 1}
        if getattr(message, "tool_calls", None):
            return _stage(state, "Research and visual tool routing completed.", messages=[message], tool_iterations=updated["tool_iterations"])
        return await _deterministic_tool_fallback(updated, "LLM tool routing returned without all required evidence and visuals.")
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        failed = {**state, "tool_iterations": int(state.get("tool_iterations", 0)) + 1}
        return await _deterministic_tool_fallback(failed, f"LLM tool routing failed ({exc.__class__.__name__}).")


async def _deterministic_tool_fallback(state: dict, reason: str) -> dict:
    sources = list(state.get("sources", []))
    charts = list(state.get("charts", []))
    logs = [reason]
    if state.get("needs_external_research") and not state.get("tavily_search_count"):
        query = " ".join(filter(None, [
            state.get("assignment_title", ""), state.get("summary", ""),
            " ".join(state.get("requirements", [])),
        ]))[:1000]
        before = len(sources)
        try:
            raw = await tavily_academic_search.ainvoke({"query": query, "max_results": 4})
            value = json.loads(raw) if isinstance(raw, str) else raw
            known = {item.get("url") for item in sources}
            sources.extend(item for item in value.get("sources", []) if isinstance(item, dict) and item.get("url") not in known)
            logs.append(f"Academic search returned {len(sources) - before} source(s).")
        except Exception as exc:
            logs.append(f"Deterministic academic search failed ({exc.__class__.__name__}).")
    if state.get("needs_charts") and not charts:
        headings = [str(item.get("heading", "")) for item in state.get("outline", []) if item.get("heading")]
        nodes = headings[:8] or ["Assignment requirements", "Design", "Evaluation", "Recommendations"]
        if len(nodes) < 2:
            nodes = ["Assignment requirements", *nodes, "Evaluation"]
        edges = [[nodes[index], nodes[index + 1]] for index in range(len(nodes) - 1)]
        try:
            raw = await generate_architecture_diagram.ainvoke({
                "title": f"{state.get('assignment_title', 'Assignment')} - concept map",
                "nodes": nodes,
                "edges": edges,
            })
            value = json.loads(raw) if isinstance(raw, str) else raw
            if value.get("path") and not value.get("error"):
                charts.append(value)
                logs.append("Generated a programmatic architecture/concept diagram from the assignment outline.")
            else:
                logs.append(f"Diagram generation returned no asset: {value.get('error', 'unknown error')}.")
        except Exception as exc:
            logs.append(f"Diagram generation failed ({exc.__class__.__name__}).")
    return _stage(
        state, " ".join(logs),
        sources=deduplicate_sources(sources), charts=charts, fallback_tools_attempted=True,
        tavily_search_count=max(1, int(state.get("tavily_search_count", 0))) if state.get("needs_external_research") else int(state.get("tavily_search_count", 0)),
    )


def collect_tool_results_node(state: dict) -> dict:
    sources = list(state.get("sources", []))
    charts = list(state.get("charts", []))
    tavily_search_count = int(state.get("tavily_search_count", 0))
    for message in state.get("messages", []):
        if getattr(message, "type", "") != "tool":
            continue
        raw = message.content
        if getattr(message, "name", "") == "tavily_academic_search":
            tavily_search_count = max(1, tavily_search_count)
        if isinstance(raw, list):
            raw = "\n".join(str(part.get("text", "")) for part in raw if isinstance(part, dict))
        try:
            value = json.loads(str(raw))
        except (TypeError, ValueError):
            continue
        sources.extend(item for item in value.get("sources", []) if isinstance(item, dict))
        if value.get("kind") in {"chart", "diagram"} and not value.get("error"):
            charts.append(value)
    return _stage(state, "Tool results added to the assignment context.", sources=deduplicate_sources(sources), charts=charts, tavily_search_count=tavily_search_count)


async def section_drafter_node(state: dict) -> dict:
    outline = state.get("outline") or _make_outline(state)
    source_lines = [f"[{i}] {source.get('title', 'Untitled')} ({source.get('year', '')}) {source.get('url', '')}\n{source.get('snippet', '')}" for i, source in enumerate(state.get("sources", []), 1)]
    prompt = ("Write directly as the student author presenting the technical analysis. Draft every requested section in one response, using concise headings exactly as supplied and preserving order. Never append the assignment title to headings. Do not describe the assignment, rubric, course, or what students are asked to do; present the analysis itself. Finish each section with complete terminal punctuation and resolve all revision notes. Use only supplied sources and exact [n] citation labels; never invent facts or quantitative data. Include a generated visual reference where relevant.\n" f"Assignment context (for technical context only): {_assignment_context(state)}\nOutline: {json.dumps(outline, ensure_ascii=False)}\n" f"Requirements: {json.dumps(state.get('requirements', []), ensure_ascii=False)}\n" f"Revision notes: {json.dumps(state.get('critique_notes', []), ensure_ascii=False)}\n" f"Visual metadata: {json.dumps(state.get('charts', []), ensure_ascii=False)}\n" f"Vetted sources:\n{chr(10).join(source_lines) or 'No sources supplied.'}")
    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        result = await invoke_groq_safe(lambda llm: llm.with_structured_output(AssignmentDraftOutput).ainvoke([SystemMessage(content=_GROQ_SYSTEM_PROMPT), HumanMessage(content=prompt)]), max_tokens=3500)
        sections = _as_payload(result).get("sections", [])
        if len(sections) != len(outline): raise ValueError("Groq returned an incomplete section list")
        normalized = []
        for spec, value in zip(outline, sections):
            data = _as_payload(value)
            if not data.get("body", "").strip(): raise ValueError("Groq returned an empty section")
            normalized.append({"heading": spec["heading"], "body": data["body"].strip(), "chart": data.get("chart")})
        configured, message = bool(state.get("configured", True)), state.get("generation_message", "")
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        context = str(state.get("instructions") or state.get("attachments_text") or state.get("assignment_title", "Assignment"))[:5000].rstrip()
        if context and context[-1] not in ".!?]": context += "."
        normalized = [{"heading": spec["heading"], "body": context, "chart": None} for spec in outline]
        configured, message = False, f"Groq drafting is unavailable ({exc.__class__.__name__}); generated a local context-only draft."
    if normalized and state.get("charts"):
        generated = next((item for item in state["charts"] if item.get("chart")), None)
        diagram = next((item for item in state["charts"] if item.get("kind") == "diagram" and item.get("path")), None)
        if generated:
            normalized[0]["chart"] = dict(normalized[0].get("chart") or generated["chart"])
            normalized[0]["chart"].setdefault("path", generated.get("path", "")); normalized[0]["chart"].setdefault("url", generated.get("url", ""))
        if diagram: normalized[0]["image"] = {"query": "Generated architecture diagram", "url": diagram.get("url", ""), "path": diagram["path"], "caption": diagram.get("caption", "Architecture diagram")}
    references = [{"id": i, "title": str(source.get("title") or "Untitled"), "url": str(source.get("url") or ""), "citation": f"{source.get('title', 'Untitled')}. {source.get('year', '')}. {source.get('url', '')}".strip()} for i, source in enumerate(state.get("sources", []), 1)]
    return _stage(state, f"Drafted {len(normalized)} assignment sections in one structured request.", draft_sections=normalized, draft_title=state.get("draft_title") or state.get("assignment_title") or "Assignment", references=references, configured=configured, generation_message=message)

def prepare_revision_node(state: dict) -> dict:
    revision = int(state.get("revision_count", 0)) + 1
    return _stage(state, f"Starting targeted revision {revision}/1.", draft_sections=[], revision_count=revision)


async def rubric_and_citation_validator_node(state: dict) -> dict:
    sections, references, notes = state.get("draft_sections", []), state.get("references", []), []
    if not sections or any(not str(section.get("body", "")).strip() for section in sections): notes.append("Every outlined section needs substantive non-empty prose.")
    for section in sections:
        heading, body = str(section.get("heading", "Section")), str(section.get("body", "")).rstrip()
        if body and not _has_terminal_punctuation(body): notes.append(f"Section '{heading}' appears truncated mid-sentence; complete it cleanly.")
    citation_matches = [int(match) for section in sections for match in re.findall(r"\[(\d+)\]", section.get("body", ""))]
    valid_ids, citation_ids = set(range(1, len(references) + 1)), set(citation_matches)
    if citation_ids - valid_ids: notes.append(f"Replace or remove citations without a matching source: {sorted(citation_ids - valid_ids)}.")
    if state.get("sources") and sum(value in valid_ids for value in citation_matches) < 3: notes.append("Add at least 3 valid inline citations across the body sections.")
    word_count = sum(len(re.findall(r"\b\w+\b", section.get("body", ""))) for section in sections)
    target = sum(int(item.get("target_word_count", 0) or 0) for item in state.get("outline", []))
    minimum_match = re.search(r"(?:at least|minimum(?: of)?)\s+(\d+)\s+words", state.get("instructions", ""), re.I)
    minimum = int(minimum_match.group(1)) if minimum_match else min(160, max(80, target // 2))
    if word_count < minimum: notes.append(f"Expand the draft to at least {minimum} words; it currently has {word_count}.")
    notes = list(dict.fromkeys(notes))
    return _stage(state, "Deterministic rubric and citation validation completed.", validation_passed=not notes, critique_notes=notes)

async def term_locked_humanizer_node(state: dict) -> dict:
    from app.humanizer.locker import TokenLocker
    from app.humanizer.metrics import analyze_text
    from app.humanizer.schemas import HumanizeMetrics

    sections = state.get("draft_sections", [])
    original_bodies = [str(section.get("body", "")) for section in sections]
    locked = [TokenLocker().lock(body, [state.get("assignment_title", ""), section.get("heading", "")]) for body, section in zip(original_bodies, sections)]
    prompt_data = [{"heading": section.get("heading", ""), "body": item.text} for section, item in zip(sections, locked)]
    tone = state.get("tone", "natural_student")
    system = "Write directly as the student author presenting the technical analysis. Polish the complete academic draft in one response. Never refer to the assignment, rubric, course instructions, or what students are asked to do. Preserve all claims, structure, citations, numbers, technical terms, and every __LOCK_n__ token exactly once. Do not add evidence. Return every section in order. Vary paragraph structures and sentence openings."
    try:
        if not settings.humanizer_enabled:
            raise RuntimeError("Humanizer is disabled")
        prompt = f"Tone: {tone}\nClass notes: {state.get('personal_notes', '')}\nStyle sample: {state.get('style_sample', '')}\nSections: {json.dumps(prompt_data, ensure_ascii=False)}"
        from langchain_core.messages import HumanMessage, SystemMessage
        result = await invoke_groq_safe(lambda llm: llm.with_structured_output(HumanizedDraftOutput).ainvoke([SystemMessage(content=system), HumanMessage(content=prompt)]), model=settings.humanizer_groq_model, max_tokens=3500)
        rewritten = _as_payload(result).get("sections", [])
        if len(rewritten) != len(sections): raise ValueError("Incomplete humanizer response")
        polished = []
        for i, section in enumerate(sections):
            body = _as_payload(rewritten[i]).get("body", "")
            body, intact = locked[i].unlock(body)
            if not intact or not body.strip() or not _has_terminal_punctuation(body): body = original_bodies[i]
            polished.append({**section, "body": body})
        configured, message = True, "Draft polished with protected terms and citations."
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        polished = [dict(section) for section in sections]
        configured = False
        message = "The original draft was kept because batch humanization was unavailable."
    before, after = analyze_text("\n\n".join(original_bodies)), analyze_text("\n\n".join(item.get("body", "") for item in polished))
    before.pop("paragraphs", None); after.pop("paragraphs", None)
    response = {"configured": configured, "refined_text": "\n\n".join(item.get("body", "") for item in polished), "before_metrics": HumanizeMetrics(**before).model_dump(mode="json"), "after_metrics": HumanizeMetrics(**after).model_dump(mode="json"), "paragraph_diagnostics": [], "message": message}
    return _stage(state, message, humanized_sections=polished, humanize_result=response, configured=bool(state.get("configured", True)) and configured)


async def _google_author_name() -> str:
    try:
        from app.repositories.google_token_repository import google_token_repository
        saved = google_token_repository.get() or {}
        stored_name = str(saved.get("profile_name") or "").strip()
        if stored_name:
            return stored_name
        from app.integrations.google_mcp import google_mcp

        token = await google_mcp.access_token()
        async with google_client() as client:
            response = await client.get(
                "https://www.googleapis.com/drive/v3/about",
                params={"fields": "user(displayName)"},
                headers={"Authorization": f"Bearer {token}"},
            )
        response.raise_for_status()
        name = str(response.json().get("user", {}).get("displayName") or "").strip()
        if name:
            google_token_repository.update_profile_name(name)
        return name
    except Exception:
        return ""


async def output_sanitizer_node(state: dict) -> dict:
    replacements = str.maketrans({
        "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2026": "...",
    })

    def clean(value):
        if isinstance(value, str):
            return value.translate(replacements)
        if isinstance(value, dict):
            return {key: clean(item) for key, item in value.items()}
        if isinstance(value, list):
            return [clean(item) for item in value]
        return value

    def clean_sections(items):
        output = []
        leaked = re.compile(r"^\s*(?:Course link|Classroom assignment|Google Drive material)\s*:.*$", re.I)
        for section in items or []:
            value = clean(dict(section))
            value["body"] = "\n".join(line for line in str(value.get("body", "")).splitlines() if not leaked.match(line)).strip()
            output.append(value)
        return output

    references = []
    for item in state.get("references", []):
        references.append(clean(dict(item)))
    author_name = state.get("author_name")
    if not author_name and state.get("load_author_profile"):
        author_name = await _google_author_name()
    return _stage(
        state, "Unicode output sanitized.", author_name=author_name or "",
        draft_title=clean(str(state.get("draft_title") or state.get("assignment_title", "Assignment"))),
        draft_sections=clean_sections(state.get("draft_sections", [])),
        humanized_sections=clean_sections(state.get("humanized_sections", [])), references=references,
        humanize_result=clean(state.get("humanize_result", {})),
    )


async def humanize_only_node(state: dict) -> dict:
    state = {**state, "draft_sections": state.get("draft_sections") or state.get("humanized_sections", [])}
    result = await term_locked_humanizer_node(state)
    return await output_sanitizer_node(result)
