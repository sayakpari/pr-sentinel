"""Review a fetched pull request: parse, split, ask the AI, validate, remove duplicates."""

from dataclasses import dataclass, field

from app.ai.provider import AIError, AIProvider, Usage
from app.ai.reviewer import Agent, review_chunk
from app.diff.build import build_diff
from app.diff.chunker import split_into_chunks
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
    usage: Usage = field(default_factory=Usage)
    diff: ParsedDiff = ParsedDiff(())


def run_review(pr: PullRequest, provider: AIProvider, agent: Agent) -> ReviewResult:
    diff, unreadable = build_diff(pr)
    chunks = split_into_chunks(diff)
    result = ReviewResult(
        ReviewStatus.COMPLETED, skipped_files=pr.skipped_files + unreadable, diff=diff
    )

    for chunk in chunks:
        try:
            answer = review_chunk(provider, agent, pr.title, chunk)
        except AIError as error:
            result.usage += error.usage
            result.errors.append(f"{agent.name}: {error}")
        else:
            result.usage += answer.usage
            result.candidates.extend(answer.output.findings)

    result.findings = deduplicate(
        [
            validate(item, diff, agent_name=agent.name, prompt_version=agent.prompt_version)
            for item in result.candidates
        ]
    )
    if result.errors:
        all_failed = len(result.errors) == len(chunks)
        result.status = ReviewStatus.FAILED if all_failed else ReviewStatus.PARTIAL
    return result
