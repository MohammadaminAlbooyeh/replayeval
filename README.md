# replayeval

Replay, evaluate, and compare LLM test cases against baselines.

## Installation

```bash
pip install replayeval
```

## Quick Start

```python
from replayeval import case, expect

@case("chatbot_greeting")
def my_test_case():
    return {"user": "hello", "expected": "hi there"}

@expect("contains", needle="hi")
def test_greeting(result):
    pass
```

## CLI

```bash
replayeval init
replayeval run
replayeval baseline
```

## License

MIT