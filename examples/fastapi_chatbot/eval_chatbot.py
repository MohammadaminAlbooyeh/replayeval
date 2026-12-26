"""Run from the repository root: replayeval run examples/fastapi_chatbot"""

from app import chatbot

from replayeval import case, expect


@case("What is the refund period?")
def test_refund(question):
    answer = chatbot(question)
    expect(answer).contains("14").max_seconds(5)
    # Needs an API key: expect(answer).judge("Polite, and makes no extra promises")


@case("Tell me a joke")
def test_off_topic(question):
    expect(chatbot(question)).contains("refunds").not_contains("14")
