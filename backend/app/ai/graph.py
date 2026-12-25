"""The review as a LangGraph graph.

LangGraph runs a set of steps (nodes) that share one state. Here it gives us two things: agents
that run in parallel, and a clear picture of the whole flow:

    load -> parse -> split -> run_agent (many, in parallel) -> validate -> deduplicate -> save
"""

import operator
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Send

from app.ai.provider import AIError, AIProvider, Usage
from app.ai.reviewer import Agent, review_chunk
from app.diff.build import build_diff
from app.diff.chunker import Chunk, split_into_chunks
from app.diff.models import ParsedDiff
from app.github.models import PullRequest, SkippedFile
from app.review.deduplicator import deduplicate
from app.review.schemas import Finding, FindingCandidate, ReviewStatus
from app.review.validator import validate


@dataclass
class ReviewResult:
    status: ReviewStatus
    findings: list[Finding] = field(default_factory=list)
    candidates: list[FindingCandidate] = field(default_factory=list)
    skipped_files: list[SkippedFile] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    ai_errors: list[AIError] = field(default_factory=list)  # the same errors, for our own code
    usage: Usage = field(default_factory=Usage)
    diff: ParsedDiff = ParsedDiff(())


@dataclass(frozen=True)
class ReviewContext:
    """Tools the steps need. They are not part of the state, because they never change."""

    load: Callable[[], PullRequest]
    provider: AIProvider
    agents: tuple[Agent, ...]
    save: Callable[[ReviewResult], None]


@dataclass(frozen=True, slots=True)
class AgentAnswer:
    """What one agent said about one chunk. `error` is set if it failed."""

    agent: Agent
    candidates: list[FindingCandidate]
    usage: Usage
    error: AIError | None = None


class ReviewState(TypedDict, total=False):
    pr: PullRequest
    diff: ParsedDiff
    chunks: list[Chunk]
    skipped_files: list[SkippedFile]
    # Parallel agents all write here. `operator.add` tells LangGraph to join their lists.
    # Without it, two writes to one key in the same step are an error.
    answers: Annotated[list[AgentAnswer], operator.add]
    findings: list[Finding]
    result: ReviewResult


class AgentTask(TypedDict):
    """The input of one parallel agent run."""

    agent: Agent
    chunk: Chunk
    title: str


def load(state: ReviewState, runtime: Runtime[ReviewContext]) -> ReviewState:
    return {"pr": runtime.context.load()}


def parse(state: ReviewState) -> ReviewState:
    diff, unreadable = build_diff(state["pr"])
    return {"diff": diff, "skipped_files": state["pr"].skipped_files + unreadable}


def split(state: ReviewState) -> ReviewState:
    return {"chunks": split_into_chunks(state["diff"])}


def start_agents(state: ReviewState, runtime: Runtime[ReviewContext]) -> list[Send] | str:
    """Start one `run_agent` for every pair of agent and chunk."""
    tasks = [
        Send("run_agent", AgentTask(agent=agent, chunk=chunk, title=state["pr"].title))
        for agent in runtime.context.agents
        for chunk in state["chunks"]
    ]
    return tasks or "validate"  # nothing to review, so no AI call


def run_agent(state: AgentTask, runtime: Runtime[ReviewContext]) -> ReviewState:
    """An AI error becomes part of the answer. If it was raised, LangGraph would stop everything."""
    agent = state["agent"]
    try:
        answer = review_chunk(runtime.context.provider, agent, state["title"], state["chunk"])
    except AIError as error:
        return {"answers": [AgentAnswer(agent, [], error.usage, error)]}
    return {"answers": [AgentAnswer(agent, answer.output.findings, answer.usage)]}


def validate_findings(state: ReviewState) -> ReviewState:
    return {
        "findings": [
            validate(
                candidate,
                state["diff"],
                agent_name=answer.agent.name,
                prompt_version=answer.agent.prompt_version,
            )
            for answer in state["answers"]
            for candidate in answer.candidates
        ]
    }


def remove_duplicates(state: ReviewState) -> ReviewState:
    return {"findings": deduplicate(state["findings"])}


def save(state: ReviewState, runtime: Runtime[ReviewContext]) -> ReviewState:
    answers = state["answers"]
    failed = [(answer.agent, answer.error) for answer in answers if answer.error is not None]
    result = ReviewResult(
        status=_final_status(len(answers), len(failed)),
        findings=state["findings"],
        candidates=[candidate for answer in answers for candidate in answer.candidates],
        skipped_files=state["skipped_files"],
        errors=[f"{agent.name}: {error}" for agent, error in failed],
        ai_errors=[error for _, error in failed],
        usage=sum((answer.usage for answer in answers), Usage()),
        diff=state["diff"],
    )
    runtime.context.save(result)
    return {"result": result}


def _final_status(answers: int, errors: int) -> ReviewStatus:
    if errors == 0:
        return ReviewStatus.COMPLETED
    return ReviewStatus.FAILED if errors == answers else ReviewStatus.PARTIAL


def _build() -> StateGraph[ReviewState, ReviewContext, ReviewState, ReviewState]:
    builder = StateGraph(ReviewState, context_schema=ReviewContext)
    builder.add_node("load", load)
    builder.add_node("parse", parse)
    builder.add_node("split", split)
    builder.add_node("run_agent", run_agent, input_schema=AgentTask)
    builder.add_node("validate", validate_findings)
    builder.add_node("deduplicate", remove_duplicates)
    builder.add_node("save", save)

    builder.add_edge(START, "load")
    builder.add_edge("load", "parse")
    builder.add_edge("parse", "split")
    builder.add_conditional_edges("split", start_agents, ["run_agent", "validate"])
    builder.add_edge("run_agent", "validate")  # waits until every agent run has finished
    builder.add_edge("validate", "deduplicate")
    builder.add_edge("deduplicate", "save")
    builder.add_edge("save", END)
    return builder


REVIEW_GRAPH = _build().compile()


def run_review_graph(context: ReviewContext, *, max_concurrency: int = 4) -> ReviewResult:
    """`max_concurrency` limits how many AI requests one review sends at the same time."""
    final = REVIEW_GRAPH.invoke(
        {"answers": []}, {"max_concurrency": max_concurrency}, context=context
    )
    result: ReviewResult = final["result"]
    return result
