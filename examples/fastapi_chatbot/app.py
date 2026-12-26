"""Example FastAPI chatbot application."""

from fastapi import FastAPI

app = FastAPI()


@app.post("/chat")
async def chat(message: str):
    return {"reply": f"Echo: {message}"}