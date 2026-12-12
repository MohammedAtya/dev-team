# Dev Team Plan

## Approved scope and decisions

User approved local, uncommitted implementation of `python3 wordcount.py`. The CLI reads all standard input, splits on Python whitespace, lowercases tokens for counting while keeping punctuation attached, and emits a JSON object of token counts. Empty or whitespace-only input emits `{}`. No dependencies are needed.

Deferred work includes options, file arguments, punctuation stripping, extra Unicode normalization, streaming optimization, packaging, and unrelated cleanup.

### Shared interface

`wordcount_core.py` exports `count_words(text: str) -> dict[str, int]`. The core owns splitting, `.lower()` normalization, and counting. `wordcount.py` reads `sys.stdin.read()`, calls the interface, and writes JSON plus a newline to stdout. Stdout contains JSON only.

### Acceptance criteria

1. CLI reads stdin and emits valid JSON mapping lowercased whitespace-delimited tokens to integer counts.
2. Case variants combine. Punctuation stays attached. Tabs and newlines delimit tokens.
3. Empty and whitespace-only input emit `{}`.
4. Lightweight repeatable assertions cover core behavior and subprocess CLI behavior, including JSON parsing and exit status.

## Approved roster and model preferences

The Medium roster has five people total and four concurrent slots including the lead. Developers start together, then the independent tester runs after developer handoffs. User approved this roster, model choices, and evidence preferences.

| Role | Owner / requested model | Purpose and evidence |
|---|---|---|
| Lead / integrator / reviewer | Current GPT-6 Codex session with exact ID unavailable | Integrate, run checks, and provide ordinary lead review with no enforced model minimum. |
| Planner / recorder | gpt-6-luna | Maintain this record. |
| Developer A | gpt-6.2-sol | Own counting core and focused repeatable assertions. |
| Developer B | gpt-6.2-sol | Own CLI and subprocess assertions. |
| Independent tester | Requested gpt-6.2-sol at rung 3 minimum | Run fresh-context acceptance checks on the integrated checkout. User accepts requested-but-unverified identity. Retain technical findings and disclose identity uncertainty in the handoff. |

No separate code reviewer is planned because this is a low-risk CLI. No cross-host judging.

## Tasks and status

| Task | Owner | Dependencies | Deliverable and check | Status |
|---|---|---|---|---|
| Counting core | Developer A | Approved `count_words` interface | `wordcount_core.py` passed direct Python assertions for plain dict output, mixed case and punctuation, Unicode whitespace, empty and whitespace-only input, and lowercase behavior. | Complete |
| CLI | Developer B | Approved `count_words` interface | `wordcount.py` and `test_wordcount.py` passed all three subprocess cases with `python3 -B -m unittest -v test_wordcount`. Exact smoke input `One one,\tONE\n` yielded `{"one": 2, "one,": 1}`. Silent import check passed. | Complete |
| Integration | Lead | Both developer handoffs | Lead confirmed the shared interface and integrated checkout. `python3 -B -m unittest -v` passed all three subcases. Smoke input `Hello HELLO\nworld! hello,\tWORLD!\n` yielded `{"hello": 2, "world!": 2, "hello,": 1}`. | Complete |
| Independent test | Independent tester | Integrated checkout | `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v` passed 1 test with 3 subcases. Six separately designed CLI subprocess cases passed on CPython 3.12.3. | Complete |

Both developers requested gpt-6.2-sol. Tester requested gpt-6.2-sol at the approved rung 3 minimum, but the host did not report an execution model for the tester's turn. Tester identity is unverified under the user's approved exception. No model switch or cross-host work was reported. Technical checks passed independently of model evidence.

## Final status and handoff

Scope is complete. No defects were observed. The six independent CLI cases covered empty input, whitespace-only input including NBSP, mixed case (`dog=4`, `cat=2`), tabs and CRLF/newline delimiters (`red=2`, `blue=1`, `green=1`), attached and standalone punctuation, and non-ASCII lowercase and whitespace (`straße=2`, `strasse=1`, `i` plus combining dot `=2`). Every case exited 0 with empty stderr and exactly one JSON object plus newline, with unique keys and exact integer counts.

Expected untracked deliverables are `wordcount_core.py`, `wordcount.py`, `test_wordcount.py`, and this plan. Lead confirmed HEAD remained `f3d204a` and no files were staged. No commit was created. Whitespace checks passed on all four files.
