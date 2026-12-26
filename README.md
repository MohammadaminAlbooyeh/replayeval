# replayeval

Regression testing for LLM-powered Python applications.

replayeval helps you find out what broke before your users do. When you change a prompt,
switch models, update your retrieval data or refactor your code, it replays a set of test
inputs against your application, compares the results with a known good baseline and
reports the differences. It tests your application, not the language model on its own.

LLM outputs vary from run to run, so exact-match tests are not enough, and checking changes
by hand is slow and easy to skip.

## How it works

```mermaid
flowchart TD
    cases["Cases in eval_*.py files, datasets or recordings"] --> app["Your application"]
    app --> checks["Checks on each answer"]
    checks --> command{"Command"}
    command -- "replayeval baseline" --> baseline[("baseline.json")]
    command -- "replayeval run" --> compare["Compare with the baseline"]
    baseline --> compare
    compare --> report["Console, Markdown or HTML report"]
    compare --> verdict{"Failing, regressed or removed case?"}
    verdict -- "no" --> passed["Exit code 0"]
    verdict -- "yes" --> failed["Exit code 1"]
```

## Install

Requires Python 3.10 or newer.

```bash
pip install replayeval                 # core
pip install "replayeval[anthropic]"    # also: [openai], [fastapi] or [all]
```

## Quick start

Put cases in files named `eval_*.py`:

```python
from replayeval import case, expect
from myapp import chatbot

@case("What is the refund period?")
def test_refund(question):
    answer = chatbot(question)
    expect(answer).contains("14")
    expect(answer).judge("Polite, and makes no extra promises")
    expect(answer).max_seconds(5)
```

`judge()` needs the `anthropic` or `openai` extra and an API key; leave it out to run for free.

```bash
replayeval init       # create replayeval.toml and an example
replayeval baseline   # save the current behaviour
replayeval run        # compare after a change
```

To try it without an API key, clone the repository and use the example, which has a fake model:

```bash
git clone https://github.com/MohammadaminAlbooyeh/replayeval.git
cd replayeval/examples/fastapi_chatbot
pip install "replayeval[fastapi]"
replayeval run        # passes; edit the answer in app.py and run again to see a regression
```

`run` exits with 0 when everything passes, 1 on a failure, a regression or a case that
disappeared, and 2 when it could not run. A case that makes no check fails.

Commit `.replayeval/baseline.json` so that CI can compare against it. It contains your
inputs and answers, so read it before committing. Run results and recordings are ignored
by git.

## GitHub Action

```yaml
name: replayeval
on: pull_request
permissions:
  contents: read
jobs:
  replayeval:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt    # your application's dependencies
      - uses: MohammadaminAlbooyeh/replayeval@v0.0.2    # or pin a commit SHA
        with:
          working-directory: "."
```

The action sets up Python 3.12, installs replayeval, runs `replayeval run` in
`working-directory` and writes the report to the job summary, also when the run fails.

- Install your application's dependencies before it, on Python 3.12. It installs only the
  core package, so add `anthropic` or `openai` to your requirements if you use them.
- Pass API keys with `env:` on the action step. Pull requests from forks get no secrets.
- Put a `replayeval.toml` in `working-directory`. Without one, the project root is the
  nearest parent with `.git`, and every evaluation under it runs.
- Commit that folder's `.replayeval/baseline.json`. Without it there is nothing to compare
  with, and only failing checks fail the job.
- To block merges, make the job a required status check in your branch protection rules.

## Checks

| Check | Passes when |
|---|---|
| `contains(text)`, `not_contains(text)` | the text is present, or absent (`ignore_case=True` optional) |
| `matches(pattern)` | the regular expression is found |
| `equals(value)` | the value is exactly equal |
| `matches_schema(Model)` | JSON or an object validates against a type or Pydantic model |
| `judge(criteria)` | an LLM judge says the criteria are met |
| `max_seconds(n)` | the case took at most `n` seconds, judge time excluded |
| `max_cost(usd)` | your application's LLM calls cost at most `usd` |
| `similar_to_baseline(0.8)` | word overlap with the baseline answer is high enough |
| `same_meaning_as_baseline()` | the judge says it matches the baseline answer |
| `retrieved(*ids)`, `retrieved_only(*ids)` | the right documents were retrieved |
| `called_tool(name, args)`, `not_called_tool(name)` | the right tool was, or was not, used |

The two baseline checks pass when there is no baseline answer yet, including during
`replayeval baseline`. `similar_to_baseline` compares wording, not meaning. In a case with
several `expect` calls, the baseline answer is the last value passed to `expect`.

## Settings

`replayeval.toml`, or `[tool.replayeval]` in `pyproject.toml`:

```toml
paths = ["."]
repeats = 3             # run each case several times
min_pass_rate = 1.0     # share of runs that must pass
concurrency = 4         # your application must be thread-safe above 1
timeout = 120           # seconds per case; 0 disables
retries = 2             # retries of a case that hits a rate limit
auto_track = true       # track Anthropic and OpenAI SDK calls
keep_runs = 100         # saved runs to keep
judge = "anthropic"     # or "openai"
# judge_model = "..."   # defaults: claude-opus-5-6, gpt-6.3-astra
mask = true             # redact personal data in saved results
# max_cost_increase = 0.2       # fail if a case costs over 20% more than the baseline
# max_latency_increase = 0.5    # fail if a case takes over 50% longer
# min_latency_delta = 0.5       # ...and at least this many seconds longer

[prices]                # USD per million tokens: [input, output]
"my-model" = [1.0, 5.0]
```

A case can override them: `@case("...", repeats=5, min_pass_rate=0.8, timeout=30)`.

The project root is the nearest folder with `replayeval.toml`, a baseline or `.git`, so you
can run from any subfolder. With paths, `run` and `baseline` only touch those cases.

The judge reads `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`. For another provider, subclass
`replayeval.judge.BaseJudge` and pass an instance to `replayeval.set_judge()`.

## Cost and latency limits

With `max_cost_increase` or `max_latency_increase` set, a case that still passes but got
too expensive or slow is reported as `over_limit`, and `run` exits with 1. If a cost limit
is set and a cost that was known in the baseline is now unknown, that also counts. Time
depends on the machine, so make the baseline where you compare it, or allow a wide margin.

## Known failures, timeouts and retries

```python
@case("...", known_failure="ticket 12: wrong currency")
```

A known failure is reported as `known` and does not block. When it starts passing it shows
as `fixed`, so you can remove the mark.

A case that exceeds its timeout fails. Python cannot kill a thread, so a stuck synchronous
call is abandoned and may keep running until the command ends. When a case raises a rate
limit or overload error, the whole case is run again (the SDKs also retry on their own).

## Conversations, retrieval and tools

```python
from replayeval import Conversation, case, expect, record_retrieval, record_tool_call

@case()
def test_follow_up():
    chat = Conversation(chatbot)          # chatbot(messages) -> str
    expect(chat.say("Can I get a refund?")).contains("14")
    expect(chat.say("And after that?")).judge("Consistent with the first answer")
    expect(chat.transcript).retrieved("refund-policy.md").not_called_tool("issue_refund")
```

Your application reports what it did with `record_retrieval("refund-policy.md")` and
`record_tool_call("issue_refund", {"order": 7})`. `not_called_tool` can only know about
tools you report. Use `say_async` for an async application.

## Datasets

```python
from replayeval import cases_from_dataset, expect

def check(row):
    expect(chatbot(row["question"])).contains(row["expected"])

cases_from_dataset("questions.csv", check)     # or .json, .jsonl
```

Rows with an `id` use it as the case name. Pass `input_key="question"` to receive one
column, and any `case()` option such as `repeats=3`.

## Cost tracking

Calls made with the Anthropic and OpenAI Python SDKs are tracked automatically. For other
providers, report each call:

```python
replayeval.record_usage("my-model", input_tokens, output_tokens)   # or cost_usd=0.002
```

Cost is shown as unknown, and `max_cost` fails, when any call cannot be priced: a model
without a price, or a response without usage (raw responses and most streaming calls;
Anthropic's `messages.stream()` is tracked). Report those with `record_usage`. The same
applies to calls from your own threads while `concurrency` is above 1.

Built-in prices cover a few Claude models; add others, including `gpt-6.3-astra` if you
use the OpenAI judge, under `[prices]`. Cached tokens are priced slightly high. Judge cost
is reported separately from your application's.

## Reports and history

```bash
replayeval run --html report.html      # old and new answers side by side, plus history
replayeval run --markdown report.md    # for a pull request
replayeval history                     # earlier runs
```

History is kept in `.replayeval/runs/` on your machine and is not committed.

## Model comparison

Read the model in your application, then list the models to try:

```python
model = replayeval.current_model() or "claude-opus-5-6"
```

```bash
replayeval models claude-opus-5-6 claude-sonnet-5-6
replayeval run --model claude-sonnet-5-6   # compare one model with the baseline
```

## Record and replay

```python
from replayeval.replay.middleware import ReplayMiddleware

app.add_middleware(ReplayMiddleware, paths=["/chat"])
```

Requests that crash the application are recorded too. In production, limit what is kept:

```python
app.add_middleware(ReplayMiddleware, paths=["/chat"], sample_rate=0.05,
                   max_file_bytes=10_000_000, max_files=5)
```

With several server processes, give each its own `storage_path`: rotation is not
coordinated between processes.

Requests and responses are appended to `.replayeval/recordings/requests.jsonl`. Review
them, copy the ones you want to keep to a tracked file, and turn them into cases:

```python
from replayeval import expect
from replayeval.replay.loader import cases_from_recordings

def check(body):
    expect(chatbot(body["message"])).judge("Answers the question politely")

cases_from_recordings("evals/recordings.jsonl", check)
```

**Masking has limits.** It redacts email addresses, phone numbers, card and IBAN numbers,
US social security numbers, IPv4 addresses, common API key formats, and the values of keys
such as `password` or `name`. It **cannot** find names or street addresses written in free
text, and it does not cover every format. It also over-masks: any 9 to 15 digit number
looks like a phone number. Check recordings before sharing them, pass your own `mask=`
function if you need more, and make sure you are allowed to record your users' requests.

## Limitations

- This is a first release. The judges and the automatic token tracking have been tested
  against simulated provider responses, not against the live Anthropic or OpenAI APIs.
- LLM judges can be wrong, so use code-based checks where possible. Judge checks send the
  question and answer to the provider you choose and add API costs.
- Passing tests reduce risk but do not guarantee correct answers in production.
- Increases in cost or latency fail a run only if you set the limits above.
- A timed-out synchronous call cannot be killed and may run until the command ends.
- Masking is pattern-based and misses names and addresses in free text.
- Recording works with ASGI applications such as FastAPI only.

## License

MIT
