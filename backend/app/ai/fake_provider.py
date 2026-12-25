"""Providers that never use a network. They cost nothing and are clearly labelled as fake."""

import json
import re
from collections.abc import Callable, Iterable

from pydantic import BaseModel

from app.ai.provider import AIProvider, Completion

_ADDED_LINE = re.compile(r"^ *(\d+) \+ (.*\S.*)$", re.MULTILINE)
_FILE_NAME = re.compile(r"^File: (.+)$", re.MULTILINE)


class FakeProvider(AIProvider):
    """Return one labelled example finding, so the whole system can be tried without a key."""

    name = "fake"

    def __init__(self) -> None:
        super().__init__("fake")

    def _complete(
        self, system_prompt: str, user_content: str, output_schema: type[BaseModel]
    ) -> Completion:
        file_name, line = _FILE_NAME.search(user_content), _ADDED_LINE.search(user_content)
        findings = []
        if file_name and line:
            findings.append(
                {
                    "category": "bug",
                    "severity": "info",
                    "title": "Example finding from the fake AI (not a real review)",
                    "file_path": file_name[1],
                    "start_line": int(line[1]),
                    "end_line": int(line[1]),
                    "explanation": "No AI model looked at this code. The fake provider always "
                    "points at the first added line, so you can see how the system works.",
                    "evidence": line[2],
                    "suggested_fix": None,
                    "confidence": 0.0,
                }
            )
        return Completion(json.dumps({"findings": findings}), 0, 0)


class ScriptedProvider(AIProvider):
    """For tests: give the prepared answers in order. An exception in the list is raised."""

    name = "scripted"

    def __init__(
        self,
        answers: Iterable[str | Exception],
        *,
        model: str = "fake",
        sleep: Callable[[float], None] = lambda _: None,
    ) -> None:
        super().__init__(model, sleep=sleep)
        self._answers = iter(answers)
        self.requests: list[tuple[str, str]] = []

    def _complete(
        self, system_prompt: str, user_content: str, output_schema: type[BaseModel]
    ) -> Completion:
        self.requests.append((system_prompt, user_content))
        answer = next(self._answers)
        if isinstance(answer, Exception):
            raise answer
        return Completion(answer, input_tokens=100, output_tokens=10)
