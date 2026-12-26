import pytest

from replayeval.case import clear_cases
from replayeval.judge import set_judge


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    clear_cases()
    yield
    clear_cases()
    set_judge(None)
