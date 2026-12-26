"""Example evaluation script for the FastAPI chatbot."""

from replayeval import case, expect


@case("chatbot_echo")
def chatbot_echo():
    return {"user": "hello", "expected": "Echo: hello"}


@expect("contains", needle="Echo:")
def test_echo(result):
    pass