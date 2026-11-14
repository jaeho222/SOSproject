import json
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from shared.schemas.candidates import Candidates  # noqa: E402
from shared.schemas.evidence import Evidence  # noqa: E402
from s5_judge.clients.claude import ClaudeResult  # noqa: E402
from s5_judge.judge import JudgeMeta  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str):
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return JudgeMeta(**data["meta"]), Candidates(**data["candidates"]), Evidence(**data["evidence"])


class FakeClient:
    """실제 API 대신 정해 둔 결과를 돌려주는 가짜 클라이언트."""

    model = "claude-opus-5-5"
    effort = "medium"

    def __init__(self, result: ClaudeResult):
        self.result = result
        self.calls = []

    def complete(self, system, content, schema):
        self.calls.append({"system": system, "content": content, "schema": schema})
        return self.result


@pytest.fixture
def tankday():
    return load_fixture("tankday")


@pytest.fixture
def clean():
    return load_fixture("clean")
