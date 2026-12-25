# ADR 0005: LangGraph flow and the default number of agents

**Status:** accepted, 2026-12-25. The default must be checked again after a real benchmark run.

## Context

One general reviewer handles bugs and security together. Two special agents might find more, but they
cost about twice as much. We do not have real numbers yet.

## Decision

- The review is a LangGraph graph: load, parse, split, run agents in parallel, validate, remove
  duplicates, save.
- `run_agent` catches AI errors and returns them as data. An exception that leaves a node stops the
  whole graph, and then the good results of the other agent would be lost.
- Retries stay in our provider class, not in LangGraph. They are the same with and without the graph,
  and they count the tokens of failed attempts.
- `max_concurrency` limits parallel AI requests. Two tests prove that the limit is respected and used.
- **The default stays the single reviewer**, because it is cheaper and nothing shows that two agents
  are better. Set `PR_SENTINEL_REVIEW_MODE=multi` to use both.

## Consequences

- The pull request is fetched before the graph starts, because we need the commit SHA to recognise a
  duplicate review. The `load` step only passes on that snapshot.
- LangGraph adds a dependency that plain Python threads could replace. It makes the flow easier to see
  and to extend with more agents.
