"""픽스처 하나를 실제 Claude API로 판결해 보는 스크립트. (요금이 나감)

사용법 (backend 폴더에서):
    python -m s5_judge.run_sample tankday
    python -m s5_judge.run_sample tankday --date 2026-07-10   # 같은 문구, 다른 날짜
    python -m s5_judge.run_sample clean --effort low
"""
import argparse
import json
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND.parent / ".env")

from shared.schemas.candidates import Candidates  # noqa: E402
from shared.schemas.evidence import Evidence  # noqa: E402
from s5_judge.clients.claude import ClaudeJudgeClient  # noqa: E402
from s5_judge.judge import JudgeMeta, judge  # noqa: E402

FIXTURES = Path(__file__).parent / "tests" / "fixtures"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fixture")
    ap.add_argument("--date", help="게시 예정일 바꿔 보기 (YYYY-MM-DD)")
    ap.add_argument("--effort", default=None, help="low / medium / high / xhigh / max")
    args = ap.parse_args()

    data = json.loads((FIXTURES / f"{args.fixture}.json").read_text(encoding="utf-8"))
    meta = JudgeMeta(**data["meta"])
    if args.date:
        meta.post_date = args.date
    client = ClaudeJudgeClient(effort=args.effort)

    start = time.time()
    verdict = judge(meta, Candidates(**data["candidates"]), Evidence(**data["evidence"]), client=client)
    elapsed = time.time() - start

    print(verdict.model_dump_json(indent=2))
    print(f"\n[{elapsed:.1f}초 · effort={client.effort}]", file=sys.stderr)


if __name__ == "__main__":
    main()
