from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.agents.nodes import (
    analyze_assignment_node,
    collect_tool_results_node,
    humanize_only_node,
    output_sanitizer_node,
    prepare_revision_node,
    research_and_tools_agent_node,
    rubric_and_citation_validator_node,
    section_drafter_node,
    term_locked_humanizer_node,
)
from app.agents.state import AssignmentGraphState
from app.agents.tools import TOOLS


def _after_research(state: AssignmentGraphState) -> str:
    if not state.get("needs_external_research") and not state.get("needs_charts"):
        return "section_drafter"
    if not state.get("messages"):
        return "section_drafter"
    if tools_condition(state) == "tools":
        return "tools"
    return "section_drafter"


def _after_validation(state: AssignmentGraphState) -> str:
    if state.get("validation_passed") or int(state.get("revision_count", 0)) >= 1:
        return "term_locked_humanizer"
    return "prepare_revision"


def _continue_drafting(state: AssignmentGraphState) -> str:
    return "rubric_and_citation_validator"


def _after_start(state: AssignmentGraphState) -> str:
    return "research_and_tools_agent" if state.get("analysis_cached") else "analyze_assignment"


builder = StateGraph(AssignmentGraphState)
builder.add_node("analyze_assignment", analyze_assignment_node)
builder.add_node("research_and_tools_agent", research_and_tools_agent_node)
builder.add_node("tools", ToolNode(TOOLS, handle_tool_errors=True))
builder.add_node("collect_tool_results", collect_tool_results_node)
builder.add_node("section_drafter", section_drafter_node)
builder.add_node("prepare_revision", prepare_revision_node)
builder.add_node("rubric_and_citation_validator", rubric_and_citation_validator_node)
builder.add_node("term_locked_humanizer", term_locked_humanizer_node)
builder.add_node("output_sanitizer", output_sanitizer_node)
builder.add_conditional_edges(START, _after_start, {"analyze_assignment": "analyze_assignment", "research_and_tools_agent": "research_and_tools_agent"})
builder.add_edge("analyze_assignment", "research_and_tools_agent")
builder.add_conditional_edges("research_and_tools_agent", _after_research, {"tools": "tools", "section_drafter": "section_drafter"})
builder.add_edge("tools", "collect_tool_results")
builder.add_edge("collect_tool_results", "research_and_tools_agent")
builder.add_conditional_edges("section_drafter", _continue_drafting, {
    "section_drafter": "section_drafter", "rubric_and_citation_validator": "rubric_and_citation_validator",
})
builder.add_conditional_edges("rubric_and_citation_validator", _after_validation, {
    "term_locked_humanizer": "term_locked_humanizer", "prepare_revision": "prepare_revision",
})
builder.add_edge("prepare_revision", "section_drafter")
builder.add_edge("term_locked_humanizer", "output_sanitizer")
builder.add_edge("output_sanitizer", END)
assignment_graph = builder.compile()

humanize_builder = StateGraph(AssignmentGraphState)
humanize_builder.add_node("humanize_only", humanize_only_node)
humanize_builder.add_edge(START, "humanize_only")
humanize_builder.add_edge("humanize_only", END)
humanize_only_graph = humanize_builder.compile()
