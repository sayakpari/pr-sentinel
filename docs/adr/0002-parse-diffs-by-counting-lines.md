# ADR 0002: Parse hunks by counting lines

**Status:** accepted, 2026-12-25

## Context

Every finding must point at a real changed line, so a wrong line number breaks the whole product.
Code inside a patch can itself look like diff syntax, for example a removed line `-- a/x` appears as
`--- a/x`.

## Decision

Our parser reads the line counts in each hunk header and consumes exactly that many lines. If the
patch and its header disagree, it raises an error. It never guesses.

## Alternatives

- **Look for the next `@@`:** shorter, but code that contains `@@` could confuse it.
- **Use a library such as `unidiff`:** less code, but line mapping is the core of this project and I
  must be able to explain it.

## Consequences

A damaged patch is reported as skipped instead of being reviewed with wrong line numbers.
