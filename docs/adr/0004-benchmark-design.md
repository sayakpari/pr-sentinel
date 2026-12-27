# ADR 0004: How the benchmark decides what is a success

**Status:** accepted, 2026-12-25, before any real run

## Context

We need honest numbers. A practice run with a fake reviewer, which always points at the first added
line, was close to 25 of 28 known bugs. So "close to the bug" alone proves almost nothing here.

## Decision

A finding matches a known bug only if all three are true:

1. It is in the same file.
2. It is at most 5 lines away from the marked lines.
3. A person agrees that it describes the same problem.

Until all matches are decided, the report shows a range from the worst to the best case.

- Several findings about the same known bug count as one success.
- Every other finding is a false positive, also on buggy cases.
- A failed review is a miss for a buggy case, and is left out for a clean case.
- With the validator, only `accepted` findings count.
- Semgrep results count only on added lines, because old problems are not caused by the pull request.
- About one third of the cases are for development. Prompts are never changed because of test cases.
- An AI compared each case with its original commit and wrote notes. The author decides on some cases using
  those notes. The others are checked a second time by the AI and count as final too. The two groups have
  separate marks, and every report shows both numbers. The same AI helped to build the dataset, so this is
  weaker than a check by another person. (Added on 2026-12-27.)

## Consequences

Deciding matches by hand takes time, and another person might decide differently. That is still better
than a high number that means nothing.
