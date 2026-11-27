"""LangGraph orchestration: guard -> route -> one specialist agent.

    START -> guard --refused--> END
               |
               v
             route --book/availability--> scheduling --> END
                   --analytics----------> analytics  --> END
                   --knowledge----------> knowledge  --> END
                   --unsupported--------> unsupported -> END

Dependencies (DB session, LLM, user, clock) are injected per run through LangGraph's
`Runtime[AgentContext]`; they are never part of the (serialisable) state.
"""

import operator
import time
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from pydantic import BaseModel

from app.modules.agents import analytics_agent, scheduling_agent
from app.modules.agents.context import AgentContext, Outcome, ask_structured, step
from app.modules.agents.nlp import route_by_rules
from app.modules.assistant import service as assistant
from app.modules.assistant.guardrails import CLINICAL_MESSAGE, EMERGENCY_MESSAGE, classify_question

ROUTE_PROMPT = (
    "Classify a clinic front-desk staff message. book = create an appointment; "
    "availability = when a clinician is free; analytics = counts, rates or utilisation; "
    "knowledge = clinic policy or procedure questions; unsupported = anything else "
    "(chit-chat, jokes, writing, translation, general knowledge).\n"
    # Few-shot examples - deliberately NOT copied from evals/agent_eval.json.
    "Examples: 'can u fit john doe in w/ dr smith fri 3' -> book; "
    "'any gaps for dr lee next wk' -> availability; "
    "'how many cancellations last week' -> analytics; "
    "'do patients need ID at check-in' -> knowledge; "
    "'write me a poem' -> unsupported; 'what's the capital of France' -> unsupported."
)


class AgentState(TypedDict, total=False):
    message: str
    intent: str
    route_source: str
    outcome: Outcome
    trace: Annotated[list[dict], operator.add]  # each node appends its step


def guard(state: AgentState, runtime: Runtime[AgentContext]) -> dict:
    started = time.perf_counter()
    result = classify_question(state["message"])
    if result.category == "admin":
        return {"trace": [step("guard", "administrative request - continue", started)]}
    message = EMERGENCY_MESSAGE if result.category == "emergency" else CLINICAL_MESSAGE
    return {
        "intent": "refused",
        "route_source": "guardrail",
        "outcome": Outcome("refused", message),
        "trace": [step("guard", f"{result.category} - refused before any model call", started)],
    }


class RouteChoice(BaseModel):
    intent: Literal["book", "availability", "analytics", "knowledge", "unsupported"]


def route(state: AgentState, runtime: Runtime[AgentContext]) -> dict:
    """Rules first (instant); the LLM is asked only when the rules aren't sure."""
    started = time.perf_counter()
    ctx = runtime.context
    intent = route_by_rules(state["message"], ctx.today)
    source = "rules"
    if intent is None:
        choice = ask_structured(ctx.llm, ROUTE_PROMPT, state["message"], RouteChoice)
        intent, source = (choice.intent, "llm") if choice else ("knowledge", "default")
    return {
        "intent": intent,
        "route_source": source,
        "trace": [step("route", f"{intent} (by {source})", started)],
    }


def scheduling(state: AgentState, runtime: Runtime[AgentContext]) -> dict:
    started = time.perf_counter()
    outcome, notes = scheduling_agent.run(runtime.context, state["message"], state["intent"])
    return {"outcome": outcome, "trace": [step("scheduling", "; ".join(notes), started)]}


def analytics(state: AgentState, runtime: Runtime[AgentContext]) -> dict:
    started = time.perf_counter()
    outcome, notes = analytics_agent.run(runtime.context, state["message"])
    return {"outcome": outcome, "trace": [step("analytics", "; ".join(notes), started)]}


def knowledge(state: AgentState, runtime: Runtime[AgentContext]) -> dict:
    started = time.perf_counter()
    ctx = runtime.context
    answer = assistant.ask(ctx.db, state["message"], ctx.llm, ctx.user)
    status = {"answered": "answered", "no_answer": "no_answer"}.get(answer.status, "refused")
    outcome = Outcome(status, answer.answer, sources=answer.sources)
    detail = f"RAG {answer.status}, grounded={answer.grounded}, top={answer.retrieval_top_score}"
    return {"outcome": outcome, "trace": [step("knowledge", detail, started)]}


def unsupported(state: AgentState, runtime: Runtime[AgentContext]) -> dict:
    started = time.perf_counter()
    reply = (
        "I can book appointments (with your confirmation), check clinician availability, "
        "report clinic metrics, and answer administrative policy questions."
    )
    return {
        "outcome": Outcome("no_answer", reply),
        "trace": [step("unsupported", "nothing to do", started)],
    }


def _after_guard(state: AgentState) -> str:
    return "refused" if "outcome" in state else "continue"


def _after_route(state: AgentState) -> str:
    return state["intent"]


def build_graph():
    builder = StateGraph(AgentState, context_schema=AgentContext)
    builder.add_node("guard", guard)
    builder.add_node("route", route)
    builder.add_node("scheduling", scheduling)
    builder.add_node("analytics", analytics)
    builder.add_node("knowledge", knowledge)
    builder.add_node("unsupported", unsupported)
    builder.add_edge(START, "guard")
    builder.add_conditional_edges("guard", _after_guard, {"refused": END, "continue": "route"})
    builder.add_conditional_edges(
        "route",
        _after_route,
        {
            "book": "scheduling",
            "availability": "scheduling",
            "analytics": "analytics",
            "knowledge": "knowledge",
            "unsupported": "unsupported",
        },
    )
    for node in ("scheduling", "analytics", "knowledge", "unsupported"):
        builder.add_edge(node, END)
    return builder.compile()


AGENT_GRAPH = build_graph()
