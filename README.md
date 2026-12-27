<p align="center"><img src="assets/logo.svg" width="88" alt="Patchwarden logo"></p>
<h1 align="center">Patchwarden</h1>
<p align="center"><b>Applies code edits from AI models and undoes them if the tests fail</b></p>
<p align="center">
  <a href="https://github.com/PRATKIG/patchwarden/actions/workflows/tests.yml"><img src="https://github.com/PRATKIG/patchwarden/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
</p>

**Patchwarden is a free, open-source tool that applies code edits written by a language model, safely.** It reads SEARCH/REPLACE blocks, changes the files, runs your tests and puts everything back if they fail. Either all edits arrive or none.

## Quick answers

| Question | Answer |
|---|---|
| **What is Patchwarden?** | A free command-line tool and library that applies code edits from AI models and undoes them if the tests fail |
| **Who is it for?** | Developers who build coding agents, or paste a model's suggestions into real projects |
| **What do I give it?** | A model's answer with SEARCH/REPLACE blocks, and a test command |
| **What do I get?** | Changed files that pass the tests, or an untouched project and the reason |
| **What does it need?** | Python 3.10 or newer, nothing else |
| **Does it cost anything?** | No. It is open source under the MIT license |

**Jump to:** [Why it exists](#why-it-exists) · [Install](#install) · [Examples](#examples) · [How it works](#how-it-works) · [Limits](#limits) · [FAQ](#faq)

## Why it exists

Language models are good at writing code and bad at line numbers. That is why some coding tools let them quote the old text and write the new one next to it. Applying those blocks sounds simple, but the details hurt: slightly wrong indentation, text that appears twice, a path that points outside the project, or an edit that breaks the build after three others were already written.

Patchwarden checks everything first, writes second, tests third and undoes the lot if something is wrong.

## Install

```bash
pip install git+https://github.com/PRATKIG/patchwarden
```

It needs Python 3.10 or newer and has no dependencies.

## Examples

The files used here are in the [`examples`](examples) folder.

### Look before you apply

The model got the indentation of its second block wrong. Patchwarden corrects it and says so.

```console
$ patchwarden examples/good.md --root examples/project --dry-run
--- a/cart.py
+++ b/cart.py
@@ -1,7 +1,9 @@
 def total(prices, discount=0):
+    if not 0 <= discount <= 1:
+        raise ValueError("discount goes from 0 to 1")
     subtotal = sum(prices)
     return subtotal - subtotal * discount
 
 
 def shipping(country):
-    return 5 if country == "DE" else 9
+    return {"DE": 5, "FR": 7}.get(country, 9)

note: cart.py: corrected the indentation of the block on line 16

Dry run. Nothing was written.
```

### A bad edit is undone

This edit looks fine but breaks the maths. The test fails, so the file goes back to how it was.

```console
$ patchwarden examples/bad.md --root examples/project --test 'python3 check.py'
--- a/cart.py
+++ b/cart.py
@@ -1,6 +1,6 @@
 def total(prices, discount=0):
     subtotal = sum(prices)
-    return subtotal - subtotal * discount
+    return subtotal - subtotal * discount / 100
 
 
 def shipping(country):

Undone. All files are back to how they were.

Traceback (most recent call last):
  File "examples/project/check.py", line 4, in <module>
    assert total([10, 20], discount=0.5) == 15, "a 50% discount on 30 should give 15"
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: a 50% discount on 30 should give 15
```

### A good edit stays

The same command with the first answer. The test passes, so the change is kept.

```console
$ patchwarden examples/good.md --root examples/project --test 'python3 check.py' | tail -n 3
note: cart.py: corrected the indentation of the block on line 16

Kept. The tests pass.
```

### Use it in an agent

`prepare` raises an error with a message meant for the model, so your agent can ask it to try again.

```python
from pathlib import Path

from patchwarden import apply, prepare

Path("hello.py").write_text("print('hello')\n")
reply = """hello.py
<<<<<<< SEARCH
print('hello')
=======
print('hello, world')
>>>>>>> REPLACE
"""
outcome = apply(prepare(reply), test="python3 hello.py")
print(outcome.kept, Path("hello.py").read_text())
```

Prints:

```text
True print('hello, world')
```

## How it works

- All blocks are read and matched first. Nothing is written until every one of them fits.
- A block has to match exactly one place. If it matches none or several, the edit is refused with a hint.
- If only the indentation is off, it is corrected and reported.
- Paths may not leave the project, not even through a link. `.git`, `.env` and key files are protected.
- Files with a known syntax must still parse. Then your test command runs, and a failure restores every file.

## Limits

- The test command runs with your rights. Use a container for code you do not trust.
- It undoes its own edits, not things your tests did, such as writing to a database.
- A passing test is only as good as the test.

## FAQ

### What is a SEARCH/REPLACE block?

A piece of old code followed by the new code that should take its place.

### What happens if the old code is not found?

The edit is refused with a hint, so the model can correct itself.

### Can a model change files outside my project?

No. Absolute paths, `..` and links that lead outside are refused.

### What does "all or nothing" mean?

If one of five edits does not fit, none is written. You never end up with half a change.

### What if I change a file while the tests run?

Your change is kept. Patchwarden only restores files that are still the way it left them, and tells you about the rest.

### Which languages does it support?

All text files. The syntax check is an extra for the formats Python can parse by itself.

## Related work

[Aider](https://github.com/Aider-AI/aider) (Apache 2.0) is a complete coding assistant that uses SEARCH/REPLACE blocks. Patchwarden is only the part that applies edits.

## More free tools

- [Loopwright](https://github.com/PRATKIG/loopwright) runs an AI agent loop that knows when to stop
- [Callmend](https://github.com/PRATKIG/callmend) repairs broken JSON from language models
- [Tracelantern](https://github.com/PRATKIG/tracelantern) shows what an AI agent did, how long it took and what it cost

Found a bug or missing something? [Open an issue](https://github.com/PRATKIG/patchwarden/issues).

## About the author

Hi, I'm Prateek. I founded [SettleBuddy](https://settlebuddy.io), one AI app for your whole move to a new country. It covers visas, housing, learning the language and settling in.

Made by **Prateek Singh** ([Instagram](https://www.instagram.com/yours_trulyprateek/)), founder of **SettleBuddy** ([settlebuddy.io](https://settlebuddy.io))
