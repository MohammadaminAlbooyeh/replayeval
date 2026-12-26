"""Example FastAPI chatbot. It answers from a fixed policy, so it needs no API key."""

from fastapi import FastAPI
from pydantic import BaseModel

from replayeval.replay.middleware import ReplayMiddleware

app = FastAPI()
app.add_middleware(ReplayMiddleware, paths=["/chat"])


class Question(BaseModel):
    message: str


def chatbot(message: str) -> str:
    """Replace this with your LLM call, and report it with replayeval.record_usage()."""
    if "refund" in message.lower():
        return "You can request a refund within 14 days of purchase."
    return "I can help with questions about refunds."


@app.post("/chat")
async def chat(question: Question) -> dict[str, str]:
    return {"reply": chatbot(question.message)}
