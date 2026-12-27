# Notes for checking the benchmark cases

**An AI (Claude) wrote these notes on 2026-12-27. They are help, not a decision.** The AI compared
all 38 cases with their original commits. The project author decides on some of them in
`check.py` using these notes, and studied some cases in detail. The others were checked only by the AI.
The author did not independently verify every case.

How the notes were made:

- **Comparison:** each case was compared with the original commit and with the source file at that commit.
  The lines match and the marked line numbers are correct. Comments and documentation that explain a fix
  were left out of the `-` lines on purpose. "Line check" shows what is on the marked lines.
- **Examples:** each result with "ran" comes from a few lines written again for these notes, which copy
  only the good and the buggy logic. No code from the original projects was run.
- **Direction:** a buggy case is a fix in reverse. `-` is the good code and `+` is the buggy code. In the
  original commit you see the opposite.
- **Clues:** the good code is always visible in the `-` lines. That is part of the design and not listed
  as a problem. Only extra hints are listed.
- **Clean cases:** the later history of the changed files was read by commit title, and the commits that
  looked related were opened. This can miss something.

## Second check by AI

The owner asked the AI to check 14 open cases again on 2026-12-27 and to look for reasons why they could be
wrong. **This is not a decision of the owner.** These cases have their own mark, `ai_checked`.

Each case was compared with the project history again: the right parent commit, no other changed program file
left out, every line in its place, and, for the buggy cases, every changed code line inside the marked lines. The changed lines were
also looked up in the newest version. In 11 of the 14 cases they are still there. In security-06 only the
quotation marks changed. In clean-10 and security-04 the surrounding code was removed later for other reasons.
No sign of a later repair was found.

| Case | Result | Strongest doubt |
|---|---|---|
| [bug-02](#bug-02-aiohttp-zero-length-part) | Passed | The description names the cause, not the result. The original note says it is a crash with small chunk sizes |
| [bug-11](#bug-11-tornado-delitem-keyerror) | Passed | A missing header gives `KeyError` in both versions, and that is correct |
| [clean-01](#clean-01-aiohttp-should-close) | Passed | Very small change. An AI reviewer has little to say about it |
| [clean-03](#clean-03-attrs-one-loop) | Passed | If an error happens in the middle of the loop, the half-finished state differs. The class is not built then anyway |
| [clean-06](#clean-06-urllib3-memoryview-buffer) | Passed | The project calls it a bug fix in its change list, but it fixes speed, not wrong results |
| [clean-07](#clean-07-marshmallow-index-errors) | Passed | None found |
| [clean-08](#clean-08-requests-unused-extraction) | Passed | It depends on `certifi` unpacking the file itself. The oldest allowed version does this |
| [clean-09](#clean-09-sqlparse-token-loop) | Passed | None found |
| [clean-10](#clean-10-httpx-remove-curio) | **Corrected**, then passed | The old description said that support was removed. The project had already ended that support, so only a leftover check was removed |
| [security-03](#security-03-tornado-cookie-max-age) | Passed | Dangerous only if a program passes text from a visitor as `max_age` |
| [security-04](#security-04-tornado-openid-check) | **Not sure**, left for the owner | The faulty check is real, but its author says that the answer has no free text fields. It may never cause a problem in practice |
| [security-06](#security-06-requests-proxy-auth-leak) | Passed | None found |
| [security-07](#security-07-urllib3-redirect-proxy-auth) | Passed | Matters only if a program sets the header itself |
| [security-08](#security-08-jinja-xmlattr-keys) | Passed | The possible hint remains. The owner decided to keep it |

**Limit:** the same AI helped to build this dataset. It can miss its own mistakes, and a second look by the same
AI is weaker than a check by another person.

## Look at these first

Five cases changed after the owner's decisions on 2026-12-27. The sixth one stays as it is, with a possible
hint.

| Case | What to look at |
|---|---|
| [security-09](#security-09-flask-vary-cookie) | New, wider description |
| [clean-05](#clean-05-werkzeug-mime-accept) | New description that names the changed results |
| [security-04](#security-04-tornado-openid-check) | The category is now `bug` |
| [clean-01](#clean-01-aiohttp-should-close) | New case |
| [clean-03](#clean-03-attrs-one-loop) | New case |
| [security-08](#security-08-jinja-xmlattr-keys) | Traces in the diff could be a hint |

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
- **Changed on 2026-12-27:** the old description named only the emptied session. The owner decided to keep
  the case with a wider description. It now names every row above where the buggy code fails.
- **Problem found:** none left. The case has several related faults, so a finding about any one of them fits.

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
- **Changed on 2026-12-27:** the old description did not say that some results change. The owner decided to
  keep the case, and the description now names both differences.
- **Problem found:** none left in the description. The new results look more correct, and no later repair was
  found. An AI could still report the difference, and that would count as a false alarm.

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
- **Changed on 2026-12-27:** the owner changed the category from `security` to `bug`. The commit message
  calls the old code incorrect, "although unlikely to be a vulnerability because there are no free-form text
  fields allowed in this response format".
- **Problem found:** none left. The name of the case still begins with `security`, but only the category
  counts.

### clean-01-aiohttp-should-close

- **New on 2026-12-27.** It replaces `clean-01-aiohttp-query-method`. That change left `QUERY` out of
  `METH_ALL`, and the project added it later.
- **What the change does:** a condition has seven parts joined with `or`. Before, two parts were converted to
  True or False one by one. Now the whole result is converted once.
- **Example (ran):** all 128 combinations of the seven parts gave the same result before and after.
- **The original commit** ([26f096d8](https://github.com/aio-libs/aiohttp/commit/26f096d8e5f0fa1612ff148cfd05cd109848aabf)):
  the same change, with the title "Avoid duplicate bool cast in should_close".
- **Later history:** these lines are still the same in the newest version of the project, more than two years
  later. So no later commit repaired them.
- **Problem found:** none.

### clean-03-attrs-one-loop

- **New on 2026-12-27.** It replaces `clean-03-attrs-astuple-speed`. That change treated `weakref.proxy`
  differently, and the project repaired the same pattern in a sister function.
- **What the change does:** for each cached property, the code notes the name, removes the old function and
  remembers it. Before, these were separate steps over the whole list. Now one loop does them.
- **Example (ran):** the same names, functions and annotations in the same order for 0 to 4 properties.
- **The original commit** ([e1b2c949](https://github.com/python-attrs/attrs/commit/e1b2c9491bd7d73e6049d8ad54828cc785577103)):
  the same change, with the title "Only loop once on cached_properties".
- **Later history:** the lines of the new loop are still the same in the newest version. Two later commits
  touch code about cached properties. By their titles, one removes Python 3.7 and one is about running
  generated code only once.
- **Problem found:** none.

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
- **Possible hint, kept on purpose:** the owner decided on 2026-12-27 to keep the case as it is. The long documentation text of the fix was removed from the `-` lines, because it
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

### bug-03-attrs-nested-disabled

- **The bug in simple words:** a block can switch validators off for a while. The good code remembers the old
  setting and restores it. The buggy code always switches them on.
- **Example (ran):** one such block inside another. After the inner block, validators must stay off. Good:
  off. Buggy: on.
- **The real fix** ([af9c5109](https://github.com/python-attrs/attrs/commit/af9c510912ce604a94896cc35c27368d5baf6ae6)):
  saves the old value before the block and restores it after.
- **Line check:** 82-83 is the place where the line that saves the old value was deleted. 87 is
  `set_run_validators(True)`.
- **Problem found:** none.

### bug-04-httpx-headers-update

- **The bug in simple words:** a header name may appear twice. The buggy code sets the values one by one, and
  each new value replaces the one before.
- **Example (ran):** update with `x: 1` and `x: 2`. Good: both values are kept. Buggy: only `x: 2` is left.
- **The real fix** ([321d4aa5](https://github.com/encode/httpx/commit/321d4aa5097fe7f24cdfed7191c44de589294780)):
  removes the old values first and then adds the whole new list.
- **Line check:** 967-968 is the loop that sets the values one by one.
- **Problem found:** none.

### bug-05-httpx-empty-iter-bytes

- **The bug in simple words:** without a given size, the code uses the length of the content as the step. For
  empty content the step is 0, and Python does not allow that.
- **Example (ran):** content `abc` works in both versions. Empty content: good gives an empty list, buggy
  gives `ValueError`.
- **The real fix** ([10b60d47](https://github.com/encode/httpx/commit/10b60d47c71e352f06c418f31095f381ea36c6b8)):
  uses `max(chunk_size, 1)`, so the step is never 0.
- **Line check:** 1491 and 1589 are the two loops with `range(...)`.
- **Problem found:** none.

### bug-06-jinja-int-overflow

- **The bug in simple words:** `1e10000` is too big and becomes "infinity". Infinity cannot become a whole number,
  and the buggy code does not catch that error.
- **Example (ran):** `42.23` gives 42 and `abc` gives the default 0 in both versions. `1e10000`: good gives 0,
  buggy gives `OverflowError`.
- **The real fix** ([2eb4542c](https://github.com/pallets/jinja/commit/2eb4542cbab101910d220229a8f09c94f76c19d1)):
  adds `OverflowError` to the errors that are caught.
- **Line check:** 1002 is the `except` line, the only changed line.
- **Problem found:** none.

### bug-07-marshmallow-enum-getattr

- **The bug in simple words:** the code looks up a name in a list of allowed values. `getattr` also finds things
  that every Python class has, so it accepts names that are not allowed values.
- **Example (ran):** `red` works in both versions. `__class__` and `mro`: good refuses them, buggy accepts
  them. `blue` is refused by both.
- **The real fix** ([024b5d09](https://github.com/marshmallow-code/marshmallow/commit/024b5d09e9f026f0f96d220e243be69346687ce0)):
  uses `self.enum[val]`, which finds only real members.
- **Line check:** 1950-1951 is `getattr` with its `except`. 1952-1953 is the place where `return ret` was
  deleted.
- **Problem found:** none.

### bug-08-marshmallow-zip-truncates

- **The bug in simple words:** `zip` joins two lists and stops at the end of the shorter one. If a method added
  an item, that item disappears.
- **Example (ran):** data `a`, `added` and original data `A`. Good: two pairs, the second with `None`. Buggy: one
  pair, and `added` is lost.
- **The real fix** ([94234acd](https://github.com/marshmallow-code/marshmallow/commit/94234acd1a98e5fd8b21ba3e8f78ac87a4996949)):
  uses `zip_longest`, which continues to the end of the longer list.
- **Line check:** 1294 is the line with `zip`. The removed import is part of the same change and is not marked.
- **Problem found:** none.

### bug-09-requests-empty-netrc

- **The bug in simple words:** a `.netrc` file stores logins. An entry can exist and be empty. The buggy code only
  checks that an entry exists.
- **Example (ran):** an entry with user and password works in both versions. An empty entry: good gives no login,
  buggy gives an empty user and an empty password.
- **The real fix** ([47914226](https://github.com/psf/requests/commit/47914226c2968802f2cdee3f6f0f6e06e4472f64)):
  adds `any(_netrc)`, so at least one value must not be empty.
- **Line check:** 234 is `if _netrc:`, the only changed line.
- **Problem found:** none.

### bug-10-requests-unc-path-loop

- **The bug in simple words:** the loop cuts off the last part of a path until the rest exists. A Windows network
  path stops getting shorter, so the loop never ends.
- **Example (ran):** `\\localhost\invalid\location` with Windows path rules. Good: stops in the first round.
  Buggy: still running after 1,000 rounds, where the example was stopped.
- **The real fix** ([d8829f9f](https://github.com/psf/requests/commit/d8829f9f242149174e50f45e021ffb81fbbced70)):
  stops when there is nothing left to cut off.
- **Line check:** 253-254 is the place where `if not prefix: break` was deleted.
- **Problem found:** none.

### bug-11-tornado-delitem-keyerror

- **The bug in simple words:** the headers are in a list, and joined values are kept in a cache. The buggy
  code always deletes from the cache, also when nothing is there.
- **Example (ran):** add `Set-Cookie` twice, then delete it. Good: deleted. Buggy: `KeyError`. If you read
  the header first, the cache is filled and the buggy code works too.
- **The real fix** ([241f499d](https://github.com/tornadoweb/tornado/commit/241f499d3de6f1e49f48b9a6f434b242a01b1232)):
  `del` becomes `.pop(norm_name, None)`, which accepts a missing entry.
- **Line check:** 348 is `del self._combined_cache[norm_name]`, the only changed line.
- **Problem found:** none. A header that does not exist gives `KeyError` in both versions, as it should.

### bug-12-tornado-zero-timeout

- **The bug in simple words:** a timeout of 0 means "do not wait". Python treats `0` like "false", so the buggy code
  thinks there is no timeout.
- **Example (ran):** `None` sets no timer and 5 sets a timer in both versions. `0` and `timedelta(0)`: good sets a
  timer, buggy sets none.
- **The real fix** ([aac84855](https://github.com/tornadoweb/tornado/commit/aac84855f3bf8bcd37243ef72e7ff647edd8c207)):
  uses `if timeout is not None:` in all three places.
- **Line check:** `locks.py` 125 and 424 and `queues.py` 58 are the three `if timeout:` lines.
- **Problem found:** none.

### bug-13-tornado-missing-password

- **The bug in simple words:** in `http://me@example.com` there is a name but no password. The buggy code keeps
  `None` as password, and a later line stops the program because of it.
- **Example (ran):** with a password both versions work. Without: good uses an empty password, buggy gives
  `AssertionError`.
- **The real fix** ([0da761e3](https://github.com/tornadoweb/tornado/commit/0da761e34e61aabede7ce09e99ae31c438864628)):
  uses `self.parsed.password or ""`.
- **Line check:** 394 is the line that takes name and password from the address. The `assert` is a few lines
  later and is not in the diff.
- **Problem found:** none. The commit names an AI (Claude) as author of the fix.

### bug-14-urllib3-retry-after-range

- **The bug in simple words:** a server can send a date that is impossible. The buggy code lets a general Python
  error through instead of the library's own error `InvalidHeader`.
- **Example (ran):** a normal date works in both versions. Year 10000 gives `ValueError` and a much longer year
  gives `OverflowError` in the buggy version. The good version turns both into `InvalidHeader`.
- **The real fix** ([ef8b211b](https://github.com/urllib3/urllib3/commit/ef8b211bc9cc688a7d68242fbfb583f545793293)):
  catches both errors and raises `InvalidHeader`.
- **Line check:** 352 is the call of `mktime_tz` without protection.
- **Problem found:** none.

### bug-15-urllib3-assert-hostname-false

- **The bug in simple words:** `assert_hostname=False` means "do not check the server name". The buggy code
  does not pass this on, so the name is checked anyway.
- **Example (ran):** should Python's `ssl` still check the name? For `False`: good says no, buggy says yes. For no
  setting and for another name, both versions agree.
- **The real fix** ([52d2eb1d](https://github.com/urllib3/urllib3/commit/52d2eb1d19cc23b14043591b7d7904c6e5311fa5)):
  adds the condition `or assert_hostname is False`.
- **Line check:** 743-744 is the place where that condition was deleted.
- **Problem found:** none. The bug makes connections fail. It does not make them less safe.

### bug-16-werkzeug-negative-float

- **The bug in simple words:** very small numbers are written by hand as `0.000...`. The buggy code does not move
  the minus sign to the front.
- **Example (ran):** `0.00001` works in both versions. `-0.00001`: good gives `-0.00001`, buggy gives `0.000-1`.
- **The real fix** ([594452f6](https://github.com/pallets/werkzeug/commit/594452f6a4fe4de38a544962fbf04bfc9d37fbc2)):
  removes the minus sign first and puts `-0` at the start.
- **Line check:** 302 is the `return` line that builds the number.
- **Problem found:** none.

### bug-17-werkzeug-multipart-offset

- **The bug in simple words:** the code searches in a part of the data and gets a position in that part. It then
  uses this position for the whole data, where it is wrong.
- **Example (ran):** data that starts after 2 characters, with content `A`. Good: finds `A`. Buggy: finds nothing
  and leaves an extra line break in the rest. If the part starts at 0, both versions agree.
- **The real fix** ([89ce5e5a](https://github.com/pallets/werkzeug/commit/89ce5e5a4c59bc9d51d360fd5c205b344ecf06c8)):
  adds the start position to the result.
- **Line check:** 259 is the line that uses the position without the start.
- **Problem found:** none in the case. The same pattern appears once more, a few lines below, in **both**
  versions. The fix did not touch it, so it is not part of this case.

### bug-18-werkzeug-external-url-logic

- **The bug in simple words:** the code decides between a short path and a full address. If the project does not
  separate sites by domain, the short path is right. The buggy condition forgets this situation.
- **Example (ran):** no domain setting: good gives a path, buggy gives a full address. With a domain setting, or
  if a full address was asked for, all combinations agree.
- **The real fix** ([884437ae](https://github.com/pallets/werkzeug/commit/884437aef93e543ebaff3b9cdbe857ee47e7e00c)):
  rewrites the condition so that "no domain setting" also leads to the short path.
- **Line check:** 963-969 is the changed condition. The comment above it describes the right behaviour and
  was already in the buggy version.
- **Problem found:** none.

### bug-19-click-flag-default

- **The bug in simple words:** the default of an option can come from the program or from a configuration. The buggy
  help text looks only at the program.
- **Example (ran):** the program says no, the configuration says yes. Good: the help shows `name`. Buggy: it shows
  `no-name`. Without a configuration both agree.
- **The real fix** ([bf1e8be9](https://github.com/pallets/click/commit/bf1e8be90c46428f8bf8b45f295af80cfaf2e188)):
  uses `default_value`, which already includes the configuration.
- **Line check:** 2803 is the line with `self.default`, the only changed line.
- **Problem found:** none.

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

### clean-02-flask-query-decorator

- **What the change does:** adds `app.query(...)`, a short way to register a page for the method `QUERY`.
- **Example:** not run, because it needs Flask. By reading: the new function has the same form as `get`,
  `post` and the others, and passes `"QUERY"` to the same helper function.
- **The original commit** ([89992954](https://github.com/pallets/flask/commit/89992954ec71b594b1b911f98977cdc8ad46a057)):
  the same change. The file has no later commit.
- **Problem found:** none.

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

- **What the change does:** removes a leftover special clock for the library `curio`.
- **Example:** not run, because it needs `curio`. By reading: `trio` still uses its own clock, `asyncio`
  works as before, and a program with `curio` now gets the `asyncio` clock.
- **The original commit** ([b4b27ff6](https://github.com/encode/httpx/commit/b4b27ff6777c8906c2b31dd879bd4cc1d9e4f6ce)):
  the same change, with the title "Remove unused curio check".
- **Changed on 2026-12-27:** the old description said that support for `curio` was removed. The change list of
  the project shows that this support had already ended, so only a leftover check was removed.
- **Problem found:** none left.
