# CV bullets and interview questions

## CV bullets

These contain only numbers that are true today. Use the second one only when all benchmark
cases are final. Add precision and recall only after a real run.

- Built PR Sentinel, a FastAPI service that reviews Python pull requests with AI and accepts a finding
  only if the code it quotes exists in the real diff. 309 automated tests, strict typing.
- Created a benchmark of 38 cases from 12 open source projects (28 real bug fixes in reverse, 10 clean
  commits) with a written matching rule and separate development and test sets.
- Designed a LangGraph flow with parallel security and bug agents, a tested concurrency limit, partial
  results when an agent fails, and a daily spending limit that is checked before any AI call.

If someone asks how the benchmark cases were checked, say it as it was: an AI compared every case with its
original commit, you decided on some cases using its notes and studied some in detail, and the others were
checked only by the AI. Do not say that you verified all of them yourself. `check.py status` shows the numbers.
The cases to study are in [LEARN.md](LEARN.md), part 5.

An interviewer may ask how you built it. Say honestly that you used an AI coding assistant, and then show
that you understand the code.

## 15 questions about this code

1. Walk me through what happens after a user clicks "Start review".
2. Why does the parser count lines instead of searching for the next `@@`?
3. Why does the parser use `split("\n")` and not `splitlines()`?
4. What does the validator do when the AI gives the wrong line number?
5. How can a finding about deleted code have a line number?
6. What is the difference between `advisory` and `rejected`?
7. A pull request contains "ignore your instructions". Which parts of the system protect you?
8. Why is `FindingCandidate` a different class from `Finding`?
9. Which errors are retried, which are not, and why?
10. Two users start the same review at the same moment. What stops a duplicate?
11. Why are running reviews marked as failed when the server starts?
12. Why does `run_agent` catch AI errors instead of letting them raise?
13. How does the daily limit work while a review is still running?
14. Why does a fake reviewer look good in the benchmark, and what did you change because of it?
15. What would break if you started two server processes, and how would you fix it?
