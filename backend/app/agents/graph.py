"""ingest, plan, research, write, diagram, image, review (with a loop back for weak sections), assemble."""
from langgraph.graph import END, START, StateGraph

from app.agents.nodes.assemble import assemble_node
from app.agents.nodes.figures import diagram_node, has_diagram_left, has_image_left, image_node
from app.agents.nodes.ingest import ingest_node
from app.agents.nodes.plan import plan_node
from app.agents.nodes.research import research_node
from app.agents.nodes.review import review_node
from app.agents.nodes.write import write_node
from app.agents.state import RunState


def next_step(state: RunState) -> str:
    """The first kind of work that is still waiting, in the order a student would do it."""
    statuses = {item["status"] for item in state["sections"]}
    if "needs_research" in statuses:
        return "research"
    if "pending" in statuses:
        return "write"
    if has_diagram_left(state):
        return "diagram"
    if has_image_left(state):
        return "image"
    return "review" if "written" in statuses else "assemble"


STEPS = {name: name for name in ("research", "write", "diagram", "image", "review", "assemble")}
builder = StateGraph(RunState)
for name, node in {"ingest": ingest_node, "plan": plan_node, "research": research_node, "write": write_node, "diagram": diagram_node,
                   "image": image_node, "review": review_node, "assemble": assemble_node}.items():
    builder.add_node(name, node)
builder.add_edge(START, "ingest")
builder.add_edge("ingest", "plan")
for name in ("plan", "research", "write", "diagram", "image", "review"):
    builder.add_conditional_edges(name, next_step, STEPS)
builder.add_edge("assemble", END)
