# Notes for checking the benchmark cases

**An AI (Claude) wrote these notes on 2026-12-27. They are help, not a decision.** The project author
decides on each case in `check.py`.

They cover the 19 cases that had no saved answer at that moment, and two saved cases where a later commit
in the original project showed something new.

How the notes were made:

- **Comparison:** each case was compared with the original commit and with the complete source file at
  that commit. In all 19 cases the lines match and the marked line numbers are correct. Comments and
  documentation that explain a fix were left out of the `-` lines on purpose. "Line
  check" shows what is on the marked lines.
- **Examples:** each result with "ran" comes from a few lines written again for these notes, which copy
  only the good and the buggy logic. No code from the original projects was run.
- **Direction:** a buggy case is a fix in reverse. `-` is the good code and `+` is the buggy code. In the
  original commit you see the opposite.
- **Clues:** the good code is always visible in the `-` lines. That is part of the design and not listed
  as a problem. Only extra hints are listed.
- **Clean cases:** the later history of the changed files was read by commit title, and the commits that
  looked related were opened. This can miss something.

## Look at these first

| Case | Saved? | What is unusual |
|---|---|---|
| [security-09](#security-09-flask-vary-cookie) | No | The description names one of at least two problems that the diff causes |
| [clean-03](#clean-03-attrs-astuple-speed) | **Yes** | The "clean" change treats weak references differently. The project later repaired the same pattern in a sister function |
| [clean-01](#clean-01-aiohttp-query-method) | **Yes** | The new method is missing from `METH_ALL`. The project added it four months later |
| [clean-05](#clean-05-werkzeug-mime-accept) | No | Described as a rewrite, but some inputs give a different result |
| [security-04](#security-04-tornado-openid-check) | No | The label is `security`, but the original author calls a vulnerability unlikely |
| [security-08](#security-08-jinja-xmlattr-keys) | No | Traces in the diff could be a hint |

To answer a saved case again: `uv run --no-sync python ../benchmarks/check.py cases NAME`

### security-09-flask-vary-cookie

- **The bug in simple words:** `Vary: Cookie` tells a cache "this page depends on the visitor's cookie, do
  not give it to others". The buggy code forgets this header in some situations.
- **Example (ran):**

  | Situation | Good code sends `Vary` | Buggy code sends `Vary` |
  |---|---|---|
  | Session is emptied | yes | **no** |
  | Empty session is only read | yes | **no** |
  | Cookie is renewed, but the page never touched the session | yes | **no** |
  | Session with data is read | yes | yes |

- **The real fix** ([8705dd39](https://github.com/pallets/flask/commit/8705dd39c4fa563ea0fe0bf84c85da8fcc98b88d)):
  checks `session.accessed` before the early `return`, and adds the header after deleting and after setting
  the cookie. Its tests cover both `/clear` and a renewed cookie.
- **Line check:** 331-332, 343-344 and 365 are the places where lines were deleted. 347-350 is the check in
  its old, late position.
- **Problem found:** the description mentions only the emptied session. The third row is a separate
  problem, and marked line 365 belongs to it. If the AI reports only that problem, it does not fit the
  description, although it is real. A wider description would solve this. The case is in the development
  split, so changing it does not affect the Semgrep result.

### clean-03-attrs-astuple-speed

**You already saved this case.** Only the new observation is listed.

- **What changed:** `has(v.__class__)` became `has(type(v))`, and `isinstance` became `issubclass`.
- **Example (ran):** for a `weakref.proxy` to an object of class `P`, `proxy.__class__` is `P`, but
  `type(proxy)` is not `P`. So the old check recognises the object behind the proxy, and the new check does
  not.
- **Problem found:** by reading the code, a proxy directly in a field was converted to a tuple before, and
  now stays a proxy. In December 2026 the project repaired the same pattern in the sister function `asdict`
  ([35eb9d15](https://github.com/python-attrs/attrs/commit/35eb9d15f8ed9523426c4179016e82fb40b29ea0)). It is a
  rare situation, and that commit does not change `astuple`. The question is whether "no known bug" still
  fits.

### clean-01-aiohttp-query-method

**You already saved this case.** Only the new observation is listed.

- **What changed:** adds the constant `METH_QUERY` and puts `QUERY` in the list of repeatable methods.
- **Problem found:** the diff shows the start of the set `METH_ALL`, but does not add `METH_QUERY` to it.
  The project added it in December 2026, as part of complete support for `QUERY`
  ([5a6b5d83](https://github.com/aio-libs/aiohttp/commit/5a6b5d83d9528b2f077fff37b60ee8258502110d)). An AI
  that reports the missing entry would get a false alarm here. The question is whether this is an
  unfinished feature or a mistake.

### clean-05-werkzeug-mime-accept

- **What the change does:** splits a type such as `text/html;level=1` into parts with normal string
  functions instead of a regular expression.
- **Example (ran):**

  | Input | Before | After |
  |---|---|---|
  | `text/html;level=1` | `text`, `html`, `level=1` | the same |
  | `text/html;a=b/c` | `text`, `html`, `a=b`, `c` | `text`, `html`, `a=b/c` |
  | `text/html` with a space at the end | `text`, `html` with the space | `text`, `html` |

- **The original commit** ([4f03444d](https://github.com/pallets/werkzeug/commit/4f03444db604edec0e818182fe6988b72d943a8e)):
  the title is only "improve `MIMEAccept` performance". The case has the same change.
- **Line check:** a clean case has no marked lines.
- **Problem found:** the result is different for a `/` inside a parameter and for spaces at the end. The
  new results look more correct, and no later repair was found. An AI could still report the difference.

### security-04-tornado-openid-check

- **The bug in simple words:** the server must answer with the line `is_valid:true`. The buggy code
  accepts that text anywhere in the answer.
- **Example (ran):**

  | Answer from the server | Good code | Buggy code |
  |---|---|---|
  | `is_valid:true` on its own line | accepts | accepts |
  | `is_valid:false`, then `note:is_valid:true` | refuses | **accepts** |
  | `is_valid:trueish` | refuses | **accepts** |

- **The real fix** ([b6e21463](https://github.com/tornadoweb/tornado/commit/b6e21463dfec0082e479b555362da9045b64df78)):
  a regular expression that needs the text as a complete line.
- **Line check:** 219 is `if b"is_valid:true" not in response.body:`.
- **Problem found:** the commit message calls the old code incorrect, "although unlikely to be a
  vulnerability because there are no free-form text fields allowed in this response format". The bug is
  real, but the label `security` is debatable. The label does not change which findings match.

### security-08-jinja-xmlattr-keys

- **The bug in simple words:** the filter writes HTML attributes. If a visitor can choose an attribute
  *name*, characters such as `/`, `>` and `=` allow extra attributes, for example `onclick`.
- **Example (ran):**

  | Name | Good code | Buggy code |
  |---|---|---|
  | `class` | accepts | accepts |
  | `a b` | refuses | refuses |
  | `x/onclick`, `x>y`, `x=y` | refuses | **accepts** |

- **The real fix** ([d6550307](https://github.com/pallets/jinja/commit/d655030770081e2dfe46f90e27620472a502289d)):
  refuses `/`, `>` and `=` too, and warns about this in the documentation.
- **Line check:** 253 is the pattern `\s`. 292-293 are the check and its error message.
- **Problem found:** the long documentation text of the fix was removed from the `-` lines, because it
  explains the bug. Two empty `-` lines remain, and a `+` line says "If any key contains a space, this
  fails". That sentence is the real old documentation. It describes the buggy rule, but does not say that
  the rule is too weak.

## Buggy cases without a serious problem

### bug-01-aiohttp-forwarded-regex

- **The bug in simple words:** the pattern for a quoted value takes as much text as possible, so it takes
  the next values too.
- **Example (ran):** `host="example.com";for="10.0.0.1"`. Good: `host` is `example.com` and `for` is
  `10.0.0.1`. Buggy: `host` is `example.com";for="10.0.0.1` and `for` is missing.
- **The real fix** ([81581145](https://github.com/aio-libs/aiohttp/commit/81581145130127e95812271d75966ac4d9a804b1)):
  `".*"` becomes `".*?"`.
- **Line check:** 120 is the line with the pattern, the only changed line.
- **Problem found:** none.

### bug-02-aiohttp-zero-length-part

- **The bug in simple words:** a length of 0 is a known length. Python treats `0` like "false", so the
  buggy code thinks the length is unknown.
- **Example (ran):**

  | Length | Good code reads by | Buggy code reads by |
  |---|---|---|
  | unknown | searching for the end | searching for the end |
  | 0 | length | **searching for the end** |
  | 5 | length | length |

- **The real fix** ([ced8133e](https://github.com/aio-libs/aiohttp/commit/ced8133ea466a3bbe39d01a42bef79a5d2dbf1b5)):
  `if self._length:` becomes `if self._length is not None:`.
- **Line check:** 389 is `if self._length:`, the only changed line.
- **Problem found:** none serious. The description gives the cause, but not the result. The change note
  says that it crashes when the caller asks for a chunk that is smaller than the boundary.

### bug-11-tornado-delitem-keyerror

- **The bug in simple words:** the headers are in a list, and joined values are kept in a cache. The buggy
  code always deletes from the cache, also when nothing is there.
- **Example (ran):** add `Set-Cookie` twice, then delete it. Good: deleted. Buggy: `KeyError`. If you read
  the header first, the cache is filled and the buggy code works too.
- **The real fix** ([241f499d](https://github.com/tornadoweb/tornado/commit/241f499d3de6f1e49f48b9a6f434b242a01b1232)):
  `del` becomes `.pop(norm_name, None)`, which accepts a missing entry.
- **Line check:** 348 is `del self._combined_cache[norm_name]`, the only changed line.
- **Problem found:** none. A header that does not exist gives `KeyError` in both versions, as it should.

### security-01-sqlparse-output-escape

- **The bug in simple words:** the tool writes SQL into a Python or PHP string. It puts `\` before a quote,
  but leaves a `\` that is already there. The two then cancel each other and the string ends too early.
- **Example (ran):** the text `\' + evil() #` between single quotes. Good: `\\\' + evil() #`, the string
  stays open. Buggy: `\\' + evil() #`, the string ends at the quote, and `evil()` becomes code.
- **The real fix** ([53ff44b5](https://github.com/andialbrecht/sqlparse/commit/53ff44b53e27cff78259acc1af015506fea60f63)):
  doubles every `\` before it handles the quotes.
- **Line check:** 65-67 is the Python version and 114-116 the PHP version. Both begin with a comment line
  that belongs to the change.
- **Problem found:** none.

### security-02-flask-key-order

- **The bug in simple words:** the library that signs sessions uses the **last** key in the list. The buggy
  code puts the current key first, so an old key signs new sessions.
- **Example (ran):** current key `current`, fallback `old`. Good: signs with `current`. Buggy: signs with
  `old`. Without fallbacks there is no difference.
- **The real fix** ([fb541598](https://github.com/pallets/flask/commit/fb54159861708558b5f5658ebdc14709d984361c)):
  starts with an empty list and adds the current key at the end.
- **Line check:** 321 is the list that starts with the current key. 325-326 is the place where
  `keys.append` was deleted.
- **Problem found:** none. The diff alone does not say that the last key is used. The reader must know the
  library `itsdangerous`.

### security-03-tornado-cookie-max-age

- **The bug in simple words:** `max_age` should be a number. The buggy code writes any text into the cookie.
- **Example (ran):** `60; Domain=evil.example`. Good: `ValueError`. Buggy: the cookie contains
  `Max-Age=60; Domain=evil.example`.
- **The real fix** ([ab4953f1](https://github.com/tornadoweb/tornado/commit/ab4953f1262636343bcc1875117f7a8c93d10509)):
  `str(max_age)` becomes `str(int(max_age))`.
- **Line check:** 729 is `morsel["max-age"] = str(max_age)`, the only changed line.
- **Problem found:** none. It is dangerous only if a program passes text from a visitor as `max_age`.

### security-05-aiohttp-shared-secure-cookie

- **The bug in simple words:** a cookie marked `Secure` may travel only over HTTPS. For shared cookies, the
  buggy code no longer checks this.
- **Example (ran):** cookies `theme` (normal) and `login` (secure), request over `http`. Good: sends
  `theme`. Buggy: sends `theme` and `login`.
- **The real fix** ([e11d2836](https://github.com/aio-libs/aiohttp/commit/e11d2836203a21bec59095498e578d37801027e7)):
  adds the check that skips secure cookies on connections that are not secure.
- **Line check:** 457-458 is the place where the check was deleted.
- **Problem found:** none.

### security-06-requests-proxy-auth-leak

- **The bug in simple words:** with HTTPS, the proxy only passes on an encrypted connection. A header in
  the request goes to the website, not to the proxy. The buggy code puts the proxy password there.
- **Example (ran):** a proxy with a password. For `http`, both versions add the header. For `https`, the
  good version does not add it, and the buggy version does.
- **The real fix** ([74ea7cf7](https://github.com/psf/requests/commit/74ea7cf7a6a27a4eeb2ae24e162bcc942a6706d5)):
  adds the condition `not scheme.startswith('https')`.
- **Line check:** 327 is `if username and password:`, the only changed line.
- **Problem found:** none.

### security-07-urllib3-redirect-proxy-auth

- **The bug in simple words:** when a redirect goes to another host, private headers must be removed. The
  buggy list forgets `Proxy-Authorization`.
- **Example (ran):** a request with `Cookie`, `Authorization`, `Proxy-Authorization` and `Accept`. After
  the redirect, good: only `Accept` is left. Buggy: `Proxy-Authorization` is left too.
- **The real fix** ([accff72e](https://github.com/urllib3/urllib3/commit/accff72ecc2f6cf5a76d9570198a93ac7c90270e)):
  adds `Proxy-Authorization` to the list.
- **Line check:** 192 is the list, now on one line.
- **Problem found:** none.

## Clean cases without a serious problem

A clean case has no marked lines, so there is no line check.

### clean-04-urllib3-parse-url-speed

- **What the change does:** returns early for simple paths and host names, where the long way gives the
  same result.
- **Example (ran):** all 3,280 paths of up to 7 characters from `/`, `.` and `a` gave the same result
  before and after. Six unusual host names did too.
- **The original commit** ([8883fd90](https://github.com/urllib3/urllib3/commit/8883fd900057ee65f553586389ecd70269f05e04)):
  the same change. No later repair of this file was found.
- **Problem found:** none.

### clean-06-urllib3-memoryview-buffer

- **What the change does:** cuts data with `memoryview`, a view on the same memory, instead of copying it.
- **Example (ran):** three chunks, read in 216 different combinations of sizes. The bytes were always the
  same as before.
- **The original commit** ([18af0a10](https://github.com/urllib3/urllib3/commit/18af0a10efc4c99dd028f7ad5a461470b9a8b0fd)):
  the same change. The file has many later commits. Judged by their titles, none repairs this change.
- **Problem found:** none.

### clean-07-marshmallow-index-errors

- **What the change does:** the setting `index_errors` was checked twice. Now it is checked once.
- **Example (ran):** the same value for the setting on and off, with no index, index 0 and index 3.
- **The original commit** ([cea3d44f](https://github.com/marshmallow-code/marshmallow/commit/cea3d44f40683832b88b792b84f4a91be032f7ad)):
  the same change. No later repair was found.
- **Problem found:** none.

### clean-08-requests-unused-extraction

- **What the change does:** uses the certificate file from `certifi` directly. Before, a helper function
  unpacked it first if it was inside a zip file.
- **Example:** not run, because it needs the real library `certifi`. The new comment in the diff says that
  `certifi` unpacks the file itself. The project needs `certifi` 2023.5.7 or newer.
- **The original commit** ([e331a288](https://github.com/psf/requests/commit/e331a288f369973f5de0ec8901c94cae4fa87286)):
  the same change.
- **Problem found:** nothing against the case. One day later, the project repaired a weakness inside that
  helper function. This change only stops calling it here, so it did not cause the weakness.

### clean-09-sqlparse-token-loop

- **What the change does:** two loops with the same content become one loop.
- **Example (ran):** a list of six numbers with different starts, ends and both directions. The result was
  always the same.
- **The original commit** ([5ab83447](https://github.com/andialbrecht/sqlparse/commit/5ab834471cf66f718536b34c6b65caab54b01793)):
  the same change. Judged by their titles, no later commit repairs it.
- **Problem found:** none.

### clean-10-httpx-remove-curio

- **What the change does:** removes the special clock for the library `curio`.
- **Example:** not run, because it needs `curio`. By reading: `trio` still uses its own clock, `asyncio`
  works as before, and a program with `curio` now gets the `asyncio` clock.
- **The original commit** ([b4b27ff6](https://github.com/encode/httpx/commit/b4b27ff6777c8906c2b31dd879bd4cc1d9e4f6ce)):
  the same change, with the title "Remove unused curio check".
- **Problem found:** none serious. Programs with `curio` behave differently, but the description says that
  this support is removed.
