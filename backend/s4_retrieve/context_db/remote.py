"""Supabase(context_entries 표)에서 사례·표현 사전·기념일을 읽어 온다.

- 환경변수 SUPABASE_URL, SUPABASE_KEY (anon 읽기 전용 키). 없으면 이 모듈은 꺼져 있고 로컬 JSON 만 쓴다.
- 검색 때마다 부르지만 SUPABASE_CACHE_SEC(기본 20초) 안에는 같은 결과를 재사용한다. 0 이면 매번 조회.
- 조회가 실패하면 마지막으로 성공한 결과를, 그것도 없으면 None 을 돌려준다 (로컬 JSON 으로 계속 진행).
- 표 구조는 supabase_schema.sql 참고. data 열은 entries/*.json 의 항목 그대로다.
"""
from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger(__name__)

TABLE = "context_entries"
KINDS = ("case", "lexicon", "calendar")
_RETRY_AFTER_FAIL = 10.0   # 실패 직후에는 이 초 동안 다시 시도하지 않는다 (요청마다 타임아웃을 기다리지 않게)

_cache: dict = {"t": 0.0, "data": None, "fail_until": 0.0}


def configured() -> bool:
    return bool(os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_KEY"))


def _http_get(url: str, key: str, timeout: float) -> list[dict]:
    req = urllib.request.Request(url, headers={"apikey": key, "Authorization": f"Bearer {key}",
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _fetch() -> list[dict]:
    base = os.environ["SUPABASE_URL"].rstrip("/")
    q = urllib.parse.urlencode({"select": "id,kind,data", "enabled": "eq.true", "order": "id", "limit": "5000"})
    return _http_get(f"{base}/rest/v1/{TABLE}?{q}", os.environ["SUPABASE_KEY"],
                     float(os.environ.get("SUPABASE_TIMEOUT_SEC", "3")))


def snapshot(force: bool = False) -> dict | None:
    """{"case": [...], "lexicon": [...], "calendar": [...]}  (각 항목은 JSON 의 한 건). 못 읽으면 None."""
    if not configured():
        return None
    now = time.monotonic()
    ttl = float(os.environ.get("SUPABASE_CACHE_SEC", "20"))
    if not force:
        if _cache["data"] is not None and now - _cache["t"] < ttl:
            return _cache["data"]
        if now < _cache["fail_until"]:
            return _cache["data"]
    try:
        rows = _fetch()
    except (urllib.error.URLError, OSError, ValueError) as e:
        log.warning("Supabase 조회 실패 — %s. %s", e, "마지막 성공 결과를 씁니다." if _cache["data"] else "로컬 JSON 으로 진행합니다.")
        _cache["fail_until"] = now + _RETRY_AFTER_FAIL
        return _cache["data"]
    data: dict[str, list] = {k: [] for k in KINDS}
    for r in sorted(rows, key=lambda r: r.get("id", 0)):
        if r.get("kind") in data and isinstance(r.get("data"), dict):
            data[r["kind"]].append(r["data"])
    _cache.update(t=now, data=data, fail_until=0.0)
    return data


def fingerprint(data: dict) -> str:
    return json.dumps(data, sort_keys=True, ensure_ascii=False)


def reset():
    _cache.update(t=0.0, data=None, fail_until=0.0)
