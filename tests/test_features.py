"""Tests for known failures, timeouts, retries, tracking, datasets, checks and reports."""

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic
import httpx
import httpx2
import openai
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from replayeval import (
    Conversation,
    case,
    cases_from_dataset,
    expect,
    record_retrieval,
    record_tool_call,
    record_usage,
)
from replayeval.case import list_cases
from replayeval.cli import app as cli
from replayeval.config import Config
from replayeval.judge import set_judge
from replayeval.judge.base import BaseJudge, Verdict
from replayeval.replay.loader import load_recordings
from replayeval.replay.middleware import ReplayMiddleware
from replayeval.runner import run_all, summarize


def run(**config):
    cases = list_cases()
    return summarize(cases, run_all(cases, Config(**config)), Config(**config))


def only(**config):
    (item,) = run(**config).values()
    return item


def test_stuck_case_times_out():
    @case(timeout=0.2)
    def check():
        time.sleep(5)

    started = time.perf_counter()
    assert "TimeoutError" in only()["failures"][0]
    assert time.perf_counter() - started < 2


def test_stuck_async_case_times_out():
    @case()
    async def check():
        await asyncio.sleep(5)

    assert "TimeoutError" in only(timeout=0.2)["failures"][0]


class RateLimitError(Exception):
    response = httpx.Response(429, headers={"retry-after": "0"})


@pytest.mark.parametrize("retries, passed", [(2, True), (1, False)])
def test_rate_limits_are_retried(retries, passed):
    calls = []

    @case()
    def check():
        calls.append(1)
        if len(calls) < 3:
            raise RateLimitError()
        expect("ok").contains("ok")

    assert only(retries=retries)["passed"] is passed


def client_for(module, body):
    base = httpx2 if module is anthropic.Anthropic else httpx
    transport = base.MockTransport(lambda request: base.Response(200, **body))
    return module(api_key="x", http_client=base.Client(transport=transport))


MESSAGE = {
    "id": "m",
    "type": "message",
    "role": "assistant",
    "model": "claude-opus-5-6",
    "content": [{"type": "text", "text": "hi"}],
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 1_000_000, "output_tokens": 0},
}


def test_anthropic_calls_are_tracked_once():
    client = client_for(anthropic.Anthropic, {"json": MESSAGE})
    original = type(client.messages).create

    @case()
    def check():
        client.messages.create(model="claude-opus-5-6", max_tokens=5, messages=[])
        record_usage("claude-opus-5-6", 1_000_000, 0)  # the app reports the same call
        client.beta.messages.create(model="claude-opus-5-6", max_tokens=5, messages=[])
        expect("x").max_cost(100)

    item = only()
    assert item["cost"] == 8.0 and item["tokens"] == 2_000_000
    assert type(client.messages).create is original  # patches are removed afterwards


def test_anthropic_stream_helper_is_tracked():
    start = {**MESSAGE, "content": [], "stop_reason": None}
    delta = {"stop_reason": "end_turn", "stop_sequence": None}
    events = [
        {"type": "message_start", "message": start},
        {"type": "message_delta", "delta": delta, "usage": {"output_tokens": 1_000_000}},
        {"type": "message_stop"},
    ]
    body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
    client = client_for(
        anthropic.Anthropic,
        {"content": body, "headers": {"content-type": "text/event-stream"}},
    )

    @case()
    def check():
        with client.messages.stream(model="claude-opus-5-6", max_tokens=5, messages=[]) as s:
            s.until_done()
        expect("x").max_cost(100)

    assert only()["cost"] == 24.0


def test_openai_calls_are_tracked_and_streams_are_unknown():
    body = {
        "id": "c",
        "object": "chat.completion",
        "created": 0,
        "model": "m",
        "choices": [],
        "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0, "total_tokens": 1_000_000},
    }
    client = client_for(openai.OpenAI, {"json": body})

    @case(name="counted")
    def counted():
        client.chat.completions.create(model="m", messages=[])
        expect("x").contains("x")

    @case(name="streamed")
    def streamed():
        client.chat.completions.create(model="m", messages=[], stream=True)
        record_usage("m", 10, 10)
        client.chat.completions.create(model="m", messages=[], stream=True)
        expect("x").contains("x")

    results = run(prices={"m": [2.0, 2.0]})
    assert results["counted"]["cost"] == 2.0
    assert results["streamed"]["cost"] is None  # one stream was never reported


def test_openai_stream_helper_can_be_reported_once():
    events = [{"type": "response.created", "sequence_number": 0, "response": {"id": "r"}}]
    body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
    client = client_for(
        openai.OpenAI, {"content": body, "headers": {"content-type": "text/event-stream"}}
    )

    @case()
    def check():
        with client.responses.stream(model="m", input="x"):
            record_usage("m", 10, 10)
        expect("x").max_cost(1)

    assert only(prices={"m": [1.0, 1.0]})["passed"]


def test_worker_thread_usage_is_not_lost():
    @case(repeats=2)
    def check():
        with ThreadPoolExecutor() as pool:
            pool.submit(record_usage, "claude-opus-5-6", 1_000_000, 0).result()
        expect("x").max_cost(1)

    assert only()["cost"] == 4.0 and not only()["passed"]


def test_judge_cost():
    class Priced(BaseJudge):
        def judge(self, criteria, answer, question=None):
            return Verdict(True, "ok", "claude-opus-5-6", 1_000_000, 0)

    set_judge(Priced())

    @case(repeats=2)
    def check():
        expect("x").judge("fine")

    item = only()
    assert item["judge_cost"] == 4.0 and item["judge_calls"] == 2 and item["cost"] is None


def test_retrieval_tools_and_conversation():
    @case()
    def check():
        chat = Conversation(lambda history: f"turn {len(history)}")
        expect(chat.say("a")).equals("turn 1")
        expect(chat.say("b")).equals("turn 3")
        record_retrieval("policy.md")
        record_tool_call("refund", {"order": 7})
        expect(chat.transcript).retrieved("policy.md").retrieved_only("policy.md")
        expect("x").called_tool("refund", {"order": 7}).not_called_tool("delete")

    assert only()["passed"]


@pytest.mark.parametrize(
    "name, content",
    [
        ("d.csv", "id,question\n1,hi\n2,bye\n"),
        ("d.jsonl", '{"id": 1, "question": "hi"}\n{"id": 2, "question": "bye"}\n'),
        ("d.json", '[{"id": 1, "question": "hi"}, {"id": 2, "question": "bye"}]'),
    ],
)
def test_datasets(name, content):
    Path(name).write_text(content)

    def check(question):
        expect(question).matches("hi|bye")

    assert cases_from_dataset(name, check, input_key="question") == 2
    assert [v["passed"] for v in run().values()] == [True, True]


def write_eval(folder, answer, extra=""):
    Path(folder).mkdir(exist_ok=True)
    Path(folder, "app.py").write_text(f"def bot():\n    return {answer!r}\n")
    Path(folder, "eval_x.py").write_text(
        "from app import bot\nfrom replayeval import case, expect\n"
        f"@case({extra})\ndef t():\n    expect(bot()).contains({answer!r})\n"
    )


def baseline_cases():
    return json.loads(Path(".replayeval/baseline.json").read_text())["cases"]


def test_folders_with_the_same_module_names():
    write_eval("a", "from a")
    write_eval("b", "from b")
    result = CliRunner().invoke(cli, ["run"])
    assert result.exit_code == 0, result.output


def test_partial_baseline_keeps_other_cases_and_subfolders_work(monkeypatch):
    runner = CliRunner()
    Path("replayeval.toml").write_text("")
    write_eval("a", "one")
    write_eval("b", "two")
    assert runner.invoke(cli, ["baseline"]).exit_code == 0
    assert runner.invoke(cli, ["baseline", "a"]).exit_code == 0
    assert sorted(baseline_cases()) == ["a/eval_x::t", "b/eval_x::t"]

    root = Path.cwd()
    monkeypatch.chdir("a")
    result = runner.invoke(cli, ["run", ".", "--html", "report.html"])
    assert result.exit_code == 0, result.output
    assert Path("report.html").exists() and not Path(".replayeval").exists()

    Path("eval_x.py").unlink()  # a deleted case is noticed in a partial run
    Path("eval_y.py").write_text(
        "from replayeval import case, expect\n@case()\ndef u():\n    expect('1').contains('1')\n"
    )
    result = runner.invoke(cli, ["run", "."])
    assert result.exit_code == 1 and "removed" in result.output
    monkeypatch.chdir(root)


def test_known_failure_does_not_block_and_history_and_html():
    runner = CliRunner()
    write_eval("a", "<script>", 'known_failure="bug 12"')
    Path("a/app.py").write_text("def bot():\n    return '<b>wrong</b>'\n")
    assert runner.invoke(cli, ["baseline"]).exit_code == 0
    result = runner.invoke(cli, ["run", "--html", "r.html"])
    assert result.exit_code == 0 and "known" in result.output
    page = Path("r.html").read_text()
    assert "bug 12" in page and "&lt;b&gt;wrong" in page and "<b>wrong" not in page
    assert "History" in page
    assert "0/1" in runner.invoke(cli, ["history"]).output


def test_similarity_to_baseline():
    runner = CliRunner()

    def write(answer):
        Path("eval_s.py").write_text(
            "from replayeval import case, expect\n@case()\ndef t():\n"
            f"    expect({answer!r}).similar_to_baseline(0.6)\n"
        )

    write("refunds are accepted within 14 days")
    assert runner.invoke(cli, ["baseline"]).exit_code == 0
    write("refunds are accepted within 14 days only")
    assert runner.invoke(cli, ["run"]).exit_code == 0
    write("no idea")
    assert runner.invoke(cli, ["run"]).exit_code == 1


def test_recording_failures_sampling_and_rotation():
    app = FastAPI()
    app.add_middleware(ReplayMiddleware, max_file_bytes=400, max_files=3)

    @app.get("/boom")
    def boom():
        raise RuntimeError("x")

    client = TestClient(app, raise_server_exceptions=False)
    for _ in range(20):
        client.get("/boom")
    files = list(Path(".replayeval/recordings").glob("*.jsonl"))
    assert len(files) == 3 and all(f.stat().st_size <= 400 for f in files)
    assert {r.status for r in load_recordings(".replayeval/recordings")} == {500}

    silent = FastAPI()
    silent.add_middleware(ReplayMiddleware, storage_path="none", sample_rate=0)
    TestClient(silent).get("/x")
    assert not Path("none").exists()
