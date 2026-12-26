# replayeval

Regression testing for LLM-powered Python applications.

replayeval helps you find out what broke before your users do. When you change a prompt,
switch models, update your retrieval data or refactor your code, it replays a set of test
inputs against your application, compares the results with a known good baseline and
reports the differences. It tests your application, not the language model on its own.

LLM outputs vary from run to run, so exact-match tests are not enough, and checking changes
by hand is slow and easy to skip.

## Installation

Requires Python 3.10 or newer. Not yet published to PyPI, so install from a checkout:

```bash
pip install ".[all]"      # or ".", ".[anthropic]", ".[openai]", ".[fastapi]"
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

```bash
replayeval init       # create replayeval.toml and an example
replayeval baseline   # save the current behaviour
replayeval run        # compare after a change
```

`run` exits with 0 when everything passes, 1 on a failure, a regression or a case that
disappeared, and 2 when it could not run. A case that makes no check fails.

Commit `.replayeval/baseline.json` so that CI can compare against it. It contains your
inputs and answers, so read it before committing. Run results and recordings are ignored
by git.

## Checks

| Check | Passes when |
|---|---|
| `contains(text)`, `not_contains(text)` | the text is present, or absent (`ignore_case=True` optional) |
| `matches(pattern)` | the regular expression is found |
| `equals(value)` | the value is exactly equal |
| `matches_schema(Model)` | JSON or an object validates against a type or Pydantic model |
| `judge(criteria)` | an LLM judge says the criteria are met |
| `max_seconds(n)` | the case took at most `n` seconds, judge time excluded |
| `max_cost(usd)` | the calls you reported cost at most `usd` |

## Settings

`replayeval.toml`, or `[tool.replayeval]` in `pyproject.toml`:

```toml
paths = ["."]
repeats = 3             # run each case several times
min_pass_rate = 1.0     # share of runs that must pass
concurrency = 4         # your application must be thread-safe above 1
judge = "anthropic"     # or "openai"
# judge_model = "..."   # defaults: claude-opus-5-6, gpt-6.3-astra
mask = true             # redact personal data in saved results

[prices]                # USD per million tokens: [input, output]
"my-model" = [1.0, 5.0]
```

A case can override them: `@case("...", repeats=5, min_pass_rate=0.8)`.

The judge reads `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`. For another provider, subclass
`replayeval.judge.BaseJudge` and pass an instance to `replayeval.set_judge()`.

## Cost tracking

Your application reports each LLM call. Without this, cost is unknown and `max_cost` fails.

```python
import replayeval

replayeval.record_usage("claude-opus-5-6", response.usage.input_tokens,
                        response.usage.output_tokens)
```

Built-in prices cover a few Claude models; add others under `[prices]`, or pass `cost_usd=`.
Judge calls are billed by your provider and are not included.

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

## CI

```yaml
- run: replayeval run --markdown report.md
- if: failure() || success()
  run: cat report.md >> "$GITHUB_STEP_SUMMARY"
```

To block merges, mark this job as a required status check in your branch protection rules.
To comment on the pull request, give the job `pull-requests: write` and run
`gh pr comment ${{ github.event.pull_request.number }} --body-file report.md` with
`GH_TOKEN` set.

## Limitations

LLM judges can be wrong, so use code-based checks where possible. Passing tests reduce risk
but do not guarantee correct answers in production. Judge checks send the question and
answer to the model provider you choose and add API costs.

## License

MIT
