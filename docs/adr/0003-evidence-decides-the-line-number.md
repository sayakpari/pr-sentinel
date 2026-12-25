# ADR 0003: Evidence decides the line number

**Status:** accepted, 2026-12-25

## Context

AI models often give a wrong line number, and sometimes invent files or code. We must never trust
their numbers, but throwing away a good finding because its number is off by two would be a waste.

## Decision

The model must quote code. The validator searches the parsed diff for that quote and takes the line
numbers from the place where it is found. If the quote appears more than once, the place closest to
the model's number wins.

- Not found: `rejected`.
- Found, and at least one matching line was added or removed: `accepted`.
- Found only on unchanged lines: `advisory`.

Quoting a removed line counts as a changed line. Deleting a check is a common way to add a bug, and a
deleted line has no number in the new file, so we use the number of its nearest neighbour.

## Consequences

- A wrong number is corrected instead of rejected. The benchmark keeps the model's original answer,
  so we can measure how much this helps.
- The validator proves that a finding points at real changed code. It does not prove that the finding
  is correct.
- Spaces are ignored when comparing, so evidence with wrong indentation still matches.
