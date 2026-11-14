import json
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from s5_judge.clients.claude import ClaudeResult  # noqa: E402
from s5_judge.inputs import parse_candidates, parse_evidence  # noqa: E402
from s5_judge.judge import JudgeMeta  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str):
    """(meta, ③ 형식 dict, ④ 형식 dict)를 돌려준다. judge()에는 dict를 그대로 넘긴다."""
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return JudgeMeta(**data["meta"]), data["candidates"], data["evidence"]


class FakeClient:
    """실제 API 대신 정해 둔 결과를 돌려주는 가짜 클라이언트."""

    model = "claude-opus-5-5"
    effort = "medium"

    def __init__(self, result: ClaudeResult = None, raises: Exception = None):
        self.result = result
        self.raises = raises
        self.calls = []

    def complete(self, system, content, schema):
        self.calls.append({"system": system, "content": content, "schema": schema})
        if self.raises:
            raise self.raises
        return self.result


@pytest.fixture
def tankday():
    return load_fixture("tankday")


@pytest.fixture
def clean():
    return load_fixture("clean")


@pytest.fixture
def parsed_tankday(tankday):
    meta, cands, evid = tankday
    return meta, parse_candidates(cands), parse_evidence(evid)
