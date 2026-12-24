"""저장소의 사례·표현 사전·기념일을 맥락 DB에 넣는다. 여러 번 실행해도 같다.

    python -m s4_retrieve.load                         # context_db/ 의 항목
    python -m s4_retrieve.load ../storage/datasets/*   # KOLD, UnSmile, KoSBi 예시 문장까지 (직접 내려받은 경우)

파일에서 지운 항목은 enabled=false로 바꿔 검색에서만 뺀다.
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from s4_retrieve import store
from s4_retrieve.loaders import load_file

HERE = Path(__file__).resolve().parent / "context_db"
MAX_EXAMPLES_PER_CATEGORY = 3000


def load_context(session: Session, root: Path = HERE) -> dict[str, int]:
    keys: list[str] = []
    counts: dict[str, int] = defaultdict(int)

    def put(kind: str, key: str, data: dict, body: str = "", categories: list[str] | None = None) -> None:
        store.upsert(session, kind, key, data, body, categories)
        keys.append(key)
        counts[kind] += 1

    for path in sorted((root / "entries").glob("*.json")):
        docs, lexicon, _ = load_file(path)
        for d in docs:
            put("case", d.id, d.extra, d.text, d.categories)
        for e in lexicon:
            put("lexicon", f"lex:{e.term}", e.to_dict(), "", e.categories)
    for c in json.loads((root / "calendar.json").read_text(encoding="utf-8")):
        put("calendar", f"cal:{c['날짜']}", c, "", c.get("카테고리") or [])
    session.execute(
        text("UPDATE context_entries SET enabled = false WHERE kind <> 'example' AND enabled AND key <> ALL(:keys)"),
        {"keys": keys},
    )
    session.commit()
    return dict(counts)


def load_examples(session: Session, files: list[Path], max_per_category: int = MAX_EXAMPLES_PER_CATEGORY) -> int:
    """공개 혐오표현 데이터셋의 문장. 저장소에는 넣지 않는다(각 데이터셋의 배포 조건을 따른다)."""
    buckets = defaultdict(list)
    for path in files:
        docs, _, _ = load_file(path)  # 자동 추출 표현은 검수 전이라 쓰지 않는다
        for d in docs:
            if d.kind == "example":
                buckets[d.source, d.categories[0]].append(d)
    rng, n = random.Random(42), 0
    for docs in buckets.values():
        for d in rng.sample(docs, min(len(docs), max_per_category)):
            store.upsert(session, "example", f"ex:{d.id}", {"label": d.label, "출처": d.source}, d.text, d.categories)
            n += 1
    session.commit()
    return n


if __name__ == "__main__":
    from app.db import SessionLocal
    from s4_retrieve.embed import NgramEmbedder

    with SessionLocal() as s:
        print(load_context(s))
        if files := [Path(p) for p in sys.argv[1:]]:
            print("예시 문장", load_examples(s, files))
        print("임베딩", store.embed_missing(s, NgramEmbedder()))
