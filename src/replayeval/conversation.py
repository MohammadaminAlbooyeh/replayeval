"""Multi-turn conversations."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any


class Conversation:
    """Drive a multi-turn exchange with your application.

    `reply` receives the message history ([{"role": ..., "content": ...}]) and returns
    the assistant's answer.

        chat = Conversation(chatbot)
        expect(chat.say("Can I get a refund?")).contains("14")
        expect(chat.say("And after that?")).judge("Stays consistent with: " + chat.transcript)
    """

    def __init__(self, reply: Callable[[list[dict[str, str]]], Any]) -> None:
        self.reply = reply
        self.messages: list[dict[str, str]] = []

    def say(self, text: str) -> str:
        self.messages.append({"role": "user", "content": text})
        answer = self.reply([dict(m) for m in self.messages])
        if inspect.iscoroutine(answer):
            answer.close()
            raise TypeError("reply is async: use `await conversation.say_async(...)`")
        return self._add(answer)

    async def say_async(self, text: str) -> str:
        self.messages.append({"role": "user", "content": text})
        return self._add(await self.reply([dict(m) for m in self.messages]))

    def _add(self, answer: str) -> str:
        self.messages.append({"role": "assistant", "content": answer})
        return answer

    @property
    def transcript(self) -> str:
        return "\n".join(f"{m['role']}: {m['content']}" for m in self.messages)
