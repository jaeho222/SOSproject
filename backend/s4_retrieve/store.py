"""맥락 DB. 항목과 벡터를 PostgreSQL에 둔다.

pgvector가 설치돼 있으면 DB가 거리를 계산하고, 없으면 같은 벡터를 읽어 numpy로 계산한다.
두 방식의 결과가 같은지는 tests/test_store.py가 확인한다. 항목이 수백 건이라 근사 인덱스는 쓰지 않는다.
"""

from __future__ import annotations

import json
from functools import lru_cache

import numpy as np
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from s4_retrieve.embed import Embedder


@lru_cache
def _vector_type(engine: Engine) -> str:
    with engine.connect() as c:
        return c.scalar(
            text(
                "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                "WHERE attrelid = 'context_embeddings'::regclass AND attname = 'embedding'"
            )
        )


def uses_pgvector(session: Session) -> bool:
    return _vector_type(session.get_bind()) == "vector"


def upsert(session: Session, kind: str, key: str, data: dict, body: str = "", categories: list[str] | None = None):
    session.execute(
        text(
            """INSERT INTO context_entries (kind, key, data, body, categories)
               VALUES (:kind, :key, CAST(:data AS jsonb), :body, :categories)
               ON CONFLICT (key) DO UPDATE
               SET data = excluded.data, body = excluded.body, categories = excluded.categories,
                   enabled = true, updated_at = now()
               WHERE (context_entries.data, context_entries.body, context_entries.enabled)
                     IS DISTINCT FROM (excluded.data, excluded.body, true)"""
        ),
        {
            "kind": kind,
            "key": key,
            "data": json.dumps(data, ensure_ascii=False),
            "body": body,
            "categories": categories or [],
        },
    )


def entries(session: Session, kind: str) -> list[dict]:
    rows = session.execute(
        text("SELECT key, data, body, categories FROM context_entries WHERE kind = :kind AND enabled ORDER BY id"),
        {"kind": kind},
    )
    return [dict(r._mapping) for r in rows]


def embed_missing(session: Session, embedder: Embedder, batch: int = 256) -> int:
    """벡터가 없거나 항목이 바뀐 뒤 다시 만들지 않은 것만 임베딩한다."""
    done = 0
    literal, cast = ("[{}]", "vector") if uses_pgvector(session) else ("{{{}}}", "real[]")
    while rows := session.execute(
        text(
            """SELECT e.id, e.body FROM context_entries e
               LEFT JOIN context_embeddings v ON v.entry_id = e.id AND v.model = :model
               WHERE e.enabled AND e.body <> '' AND (v.entry_id IS NULL OR v.updated_at < e.updated_at)
               ORDER BY e.id LIMIT :batch"""
        ),
        {"model": embedder.name, "batch": batch},
    ).all():
        vectors = embedder.encode([r.body for r in rows])
        session.execute(
            text(
                f"""INSERT INTO context_embeddings (entry_id, model, embedding)
                    VALUES (:id, :model, CAST(:v AS {cast}))
                    ON CONFLICT (entry_id, model) DO UPDATE
                    SET embedding = excluded.embedding, updated_at = clock_timestamp()"""
            ),
            [
                {"id": r.id, "model": embedder.name, "v": literal.format(",".join(f"{x:.6g}" for x in v))}
                for r, v in zip(rows, vectors, strict=True)
            ],
        )
        session.commit()
        done += len(rows)
    return done


def search(
    session: Session, embedder: Embedder, query: str, kind: str, k: int, containing: list[str] | None = None
) -> list[dict]:
    """코사인 유사도 상위 k개. containing을 주면 그 글자가 들어간 항목만 본다."""
    q = embedder.encode([query])[0]
    if not query.strip() or not np.any(q):
        return []
    where = "e.kind = :kind AND e.enabled AND v.model = :model"
    params: dict = {"kind": kind, "model": embedder.name, "k": k}
    if containing:
        where += " AND EXISTS (SELECT 1 FROM unnest(CAST(:terms AS text[])) t WHERE position(t IN e.body) > 0)"
        params["terms"] = containing
    base = f"FROM context_entries e JOIN context_embeddings v ON v.entry_id = e.id WHERE {where}"
    if uses_pgvector(session):
        params["q"] = "[" + ",".join(f"{x:.6g}" for x in q) + "]"
        rows = session.execute(
            text(
                f"""SELECT e.key, e.data, e.body, e.categories, 1 - (v.embedding <=> CAST(:q AS vector)) AS score
                    {base} ORDER BY v.embedding <=> CAST(:q AS vector), e.id LIMIT :k"""
            ),
            params,
        )
        return [dict(r._mapping) for r in rows]
    rows = session.execute(
        text(f"SELECT e.key, e.data, e.body, e.categories, v.embedding {base} ORDER BY e.id"), params
    )
    found = [dict(r._mapping) for r in rows]
    if not found:
        return []
    scores = np.array([r.pop("embedding") for r in found], dtype=np.float32) @ q
    return [{**found[i], "score": float(scores[i])} for i in np.argsort(-scores, kind="stable")[:k]]
