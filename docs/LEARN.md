# How the important parts work

Read one part, open the file next to it, then answer the questions without looking.

## 1. The diff parser

File: `backend/app/diff/parser.py`

GitHub sends each changed file as a **patch**. A patch is a list of **hunks**. A hunk is one block of
changes with a few unchanged lines around it:

```text
@@ -10,3 +10,3 @@
 def total(items, count):
-    if count == 0: return 0
+    result = sum(items) / count
     return result
```

The header says: the old part starts at line 10 and has 3 lines, and the new part starts at line 10 and
has 3 lines. The first character of each line shows its kind:

| First character | Kind | Old number | New number |
|---|---|---|---|
| space | unchanged | goes up by 1 | goes up by 1 |
| `-` | removed | goes up by 1 | none |
| `+` | added | none | goes up by 1 |

So the parser keeps two counters. In the example, `result = ...` is line 11 of the new file.

Three details matter:

1. **It counts.** The header says how many lines to expect, and the parser reads exactly that many. Code
   that contains `@@` or starts with `--` cannot confuse it.
2. **It refuses bad input.** If the lines do not fit the header, it raises an error. The file is then
   skipped with a reason. A wrong line number would be worse than no review.
3. **`\ No newline at end of file` is a note**, not a line, so it is not counted.

`is_changed_line(file, line)` is true only for added lines of the new file.

**Questions**

1. In `@@ -1 +1 @@` there are no counts. What does that mean?
2. What are the old and new numbers of an added line?
3. How was the parser checked against real data, apart from the unit tests?

<details><summary>Short answers</summary>

1. Each missing count is 1.
2. It has no old number. Its new number is the current new counter.
3. Its added and removed counts were compared with GitHub's own counts for 9 files in 3 real pull
   requests. Later, 476 lines of the benchmark cases were compared with the real files.
</details>

## 2. The validator

File: `backend/app/review/validator.py`

An AI can invent a file, a line number or code. It cannot invent code that is **really in our diff**. So
the model must quote the code it means. We call this the **evidence**.

The validator is normal Python, not another AI call. For each finding it asks:

1. **Is the file in the diff?** If not: `rejected`.
2. **Is the evidence in that file's diff?** It searches the new code, the old code, and both together as
   shown in the diff. It ignores differences in spaces. Not found: `rejected`.
3. **Where is it?** The real line numbers replace the AI's numbers. If the code is there several times,
   the place closest to the AI's number wins.
4. **Was one of those lines changed?** Yes: `accepted`. No: `advisory`, because the code is real but this
   pull request did not change it.

Example: the AI says line 77, but the quoted code is on line 2. The finding is accepted with line 2.

**Deleted code:** removing a check is a common way to add a bug. The deleted line has no number in the new
file, so the finding gets the number of the nearest line that still exists.

After that, the **deduplicator** joins findings in the same file with overlapping lines and the same
category or the same evidence. The most severe one stays. The others are kept as `rejected` with the
reason, so nothing disappears silently.

**Be honest about the limit:** the validator proves that a finding is about real changed code. It cannot
prove that the finding is right. Only the benchmark can show how often it is right.

**Questions**

1. Why not simply ask a second AI to check the first one?
2. The AI quotes real code from another file of the same pull request. What happens?
3. Why is very short evidence, such as `)`, rejected?

<details><summary>Short answers</summary>

1. A second AI can make mistakes too, costs money, and can also be tricked by text in the code. A text
   search always gives the same result and can be tested.
2. It is rejected. The evidence must be in the file that the finding names.
3. It appears almost everywhere, so finding it proves nothing.
</details>

## 3. The benchmark

Files: `benchmarks/metrics.py`, `benchmarks/build_cases.py`, `benchmarks/results_file.py`

To know if the reviewer is good, we need pull requests where we already know the answer. We take a real bug
fix and **turn it around**: the diff then goes from the fixed code to the buggy code, as if someone was
adding the bug. Comments that explain the fix are removed, because they would give the answer away.

- **True positive (TP):** the known bug was found.
- **False negative (FN):** the known bug was missed.
- **False positive (FP):** a finding that is not the known bug.

| Metric | Formula | Question it answers |
|---|---|---|
| Precision | TP / (TP + FP) | When it reports something, how often is it right? |
| Recall | TP / (TP + FN) | How many of the known bugs did it find? |
| F1 | 2 TP / (2 TP + FP + FN) | One number that is high only if both are high |

A made-up example: 3 bugs found, 1 missed, 3 wrong findings. Precision is 3/6 = 50%, recall is 3/4 = 75%,
and F1 is 6/10 = 60%.

If we divide by zero, the result is "n/a", not 0. A reviewer that says nothing has recall 0, but its
precision is unknown.

**The most important lesson:** in a practice run, a fake reviewer that always points at the first added line
was near 25 of the 28 bugs. The pull requests are so small that everything is near the bug. That is why
"near" is not enough, and a person must agree that a finding describes the same problem. Until then, the
report shows a range from the worst to the best case.

**Development and test sets:** you may improve the prompt by looking at the 12 development cases. The 26
test cases are only for the final number. If you improve the prompt with them, the number no longer tells
you how it works on new code.

**Questions**

1. Why do we need clean pull requests?
2. The reviewer finds a real problem that nobody labelled. How is it counted, and is that fair?
3. Why is a failed review a miss for a buggy case, but left out for a clean case?

<details><summary>Short answers</summary>

1. They show how often the reviewer raises a false alarm when nothing is known to be wrong.
2. As a false positive. That is not fair, so the report lists it as a limit.
3. In both cases the choice does not flatter us. Counting a failed clean case as "no false alarm" would
   make the reviewer look better although nothing was checked.
</details>

## 4. The LangGraph flow

File: `backend/app/ai/graph.py`

LangGraph runs steps called **nodes**. **Edges** say which node comes next. All nodes share one **state**,
which is a dictionary. A node reads the state and returns only the keys it wants to change.

```text
load -> parse -> split -> run_agent (many at once) -> validate -> deduplicate -> save
```

- **Fan-out:** after `split`, the function `start_agents` returns one `Send` for every pair of agent and
  chunk. Two agents and three chunks make six runs of `run_agent`.
- **Reducer:** all six write to `answers` at the same time. `Annotated[list, operator.add]` tells LangGraph
  to join the lists. Without it, LangGraph raises an error.
- **Fan-in:** `validate` starts only when all `run_agent` runs have finished.
- **Concurrency limit:** `max_concurrency` says how many run at the same time. A test counts the running
  requests: with limit 3 there are never more than 3, and 3 is really reached.
- **Errors are data:** `run_agent` catches an AI error and puts it in its answer. Some errors make the review
  `partial`, and only errors make it `failed`. If the error was raised, the whole graph would stop and the
  other agent's good results would be lost.

**Questions**

1. Could you write this without LangGraph? What would you use?
2. Why are retries in the provider class and not in LangGraph?
3. Are two agents better than one?

<details><summary>Short answers</summary>

1. Yes, with a thread pool. LangGraph makes the flow easier to see and to extend, but it is one more
   dependency.
2. They then work the same way everywhere, and the tokens of failed attempts are counted.
3. We do not know yet. They cost about twice as much, so one reviewer stays the default until a real
   benchmark run shows a clear advantage.
</details>

## 5. Ten benchmark cases to study

These ten cover different ideas, are short enough to explain in two minutes, and lead to questions about the
project itself.

| | Case | Kind | What you learn |
|---|---|---|---|
| 1 | [bug-01-aiohttp-forwarded-regex](CASE_NOTES.md#bug-01-aiohttp-forwarded-regex) | Bug | greedy and lazy patterns |
| 2 | [bug-03-attrs-nested-disabled](CASE_NOTES.md#bug-03-attrs-nested-disabled) | Bug | saving and restoring a setting |
| 3 | [bug-12-tornado-zero-timeout](CASE_NOTES.md#bug-12-tornado-zero-timeout) | Bug | the difference between `0` and `None` |
| 4 | [bug-17-werkzeug-multipart-offset](CASE_NOTES.md#bug-17-werkzeug-multipart-offset) | Bug | positions in a slice |
| 5 | [security-01-sqlparse-output-escape](CASE_NOTES.md#security-01-sqlparse-output-escape) | Security | escaping in the right order |
| 6 | [security-02-flask-key-order](CASE_NOTES.md#security-02-flask-key-order) | Security | changing a secret key |
| 7 | [security-05-aiohttp-shared-secure-cookie](CASE_NOTES.md#security-05-aiohttp-shared-secure-cookie) | Security | a bug that is only a deleted check |
| 8 | [security-09-flask-vary-cookie](CASE_NOTES.md#security-09-flask-vary-cookie) | Security | caches and private pages |
| 9 | [clean-04-urllib3-parse-url-speed](CASE_NOTES.md#clean-04-urllib3-parse-url-speed) | Clean | a shortcut that must not change results |
| 10 | [clean-05-werkzeug-mime-accept](CASE_NOTES.md#clean-05-werkzeug-mime-accept) | Clean | what counts as a false alarm |

**How to study one case, about 10 minutes:**

1. Open its file in `benchmarks/cases/` and read only the diff. Say what the change does.
2. Say what could go wrong, with one example input.
3. Now read the notes and open the original commit. Compare them with your answer.
4. Close everything and explain the case aloud in two minutes.

Seven of the ten are test cases. Learn from them, but do not use them for ideas to improve the prompts. The
development cases here are bug-03, bug-12 and security-09.

**What to say about the checking:** "An AI compared every case with its original commit. I decided on some
cases using its notes and studied some in detail. The others were checked only by the AI, and every report shows
both numbers." Say this only about cases you really studied, and
never say that you verified all 38 yourself.

**Questions**

1. **bug-01:** why not use `"[^"]*"`, so "everything except a quote"?
2. **bug-03:** why is the setting restored in `finally`?
3. **bug-12:** which other values does `if timeout:` treat like "no timeout"?
4. **bug-17:** why does this bug appear only sometimes?
5. **security-01:** why must `\` be escaped before the quotes, and not after?
6. **security-02:** why could this bug stay unnoticed while everything seems to work?
7. **security-05:** the diff only deletes lines. How can a finding have a line number?
8. **security-09:** the diff causes several faults. How is it counted if the AI reports only one, or all?
9. **clean-04:** 3,280 paths gave the same result. Does that prove that the change is safe?
10. **clean-05:** the AI correctly says that some results change. How is that counted?

<details><summary>Short answers</summary>

1. A quoted value may contain an escaped quote, such as `\"`. That pattern would stop there. The lazy pattern
   continues until a quote is followed by `;` or the end.
2. `finally` also runs if the code in the block raises an error. Otherwise the validators could stay off.
3. `0`, `0.0` and `timedelta(0)`. In general, Python treats zero and everything empty as false.
4. The position is wrong only if the part does not start at 0, and only while the closing boundary has not
   arrived yet.
5. Escaping a quote adds a new `\`. If `\` is escaped afterwards, that new one is doubled too, and the quote
   is free again.
6. All keys in the list are accepted when a session is read, so users stay logged in. Only the signature of
   new sessions is wrong. The old key, which should go away, is still in use.
7. The deleted line has no number in the new file. The validator uses the nearest line that still exists. See
   part 2.
8. Both count as one success, because one case is one known bug. A person must agree that the finding fits the
   description.
9. No. It shows the same result for short paths made of three characters. The reason comes from reading the
   code: without a `.` or `..` part there is nothing to remove.
10. As a false alarm, because the case has no known bug. That can be unfair, and the report lists it as a
    limit.
</details>
