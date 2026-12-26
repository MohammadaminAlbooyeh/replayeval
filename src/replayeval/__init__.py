"""replayeval: regression testing for LLM-powered Python applications."""

from replayeval.case import case
from replayeval.context import current_model, record_retrieval, record_tool_call, record_usage
from replayeval.conversation import Conversation
from replayeval.datasets import cases_from_dataset, load_dataset
from replayeval.expect import expect
from replayeval.judge import set_judge
from replayeval.models import Case, Result

__all__ = [
    "Case",
    "Conversation",
    "Result",
    "case",
    "cases_from_dataset",
    "current_model",
    "expect",
    "load_dataset",
    "record_retrieval",
    "record_tool_call",
    "record_usage",
    "set_judge",
]

__version__ = "0.1.0"
