"""기존 JSON 항목(entries/*.json, calendar.json)을 Supabase 에 넣을 SQL 로 만든다.

    python -m s4_retrieve.context_db.to_sql          # → storage/context_seed.sql

만들어진 파일 내용을 Supabase 대시보드 → SQL Editor 에 붙여 넣고 Run.
(supabase_schema.sql 을 먼저 실행해 표를 만들어 둔다.) 여러 번 실행해도 같은 항목은 덮어쓴다.
서비스 비밀 키가 필요 없다.
"""
import json
from pathlib import Path

from ..retrieve import repo_path

HERE = Path(__file__).resolve().parent


def _key(kind: str, r: dict) -> str:
    if kind == "case":
        return f"case:{r.get('사례명') or r.get('title') or json.dumps(r, ensure_ascii=False)[:60]}"
    if kind == "lexicon":
        return f"lexicon:{r.get('표현') or r.get('term')}"
    return f"calendar:{r.get('날짜')}:{r.get('이름')}"


def _lit(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def rows():
    for f in sorted((HERE / "entries").glob("*.json")):
        kind = "lexicon" if f.name.startswith("lexicon") else "case" if f.name.startswith("cases") else None
        if kind:
            for r in json.loads(f.read_text(encoding="utf-8")):
                yield kind, r
    cal = HERE / "calendar.json"
    if cal.exists():
        for r in json.loads(cal.read_text(encoding="utf-8")):
            yield "calendar", r


def main():
    lines = ["-- 자동 생성: python -m s4_retrieve.context_db.to_sql", ""]
    n = 0
    for kind, r in rows():
        lines.append(
            "insert into public.context_entries (kind, key, data) values "
            f"({_lit(kind)}, {_lit(_key(kind, r))}, {_lit(json.dumps(r, ensure_ascii=False))}::jsonb) "
            "on conflict (key) do update set data = excluded.data, enabled = true;")
        n += 1
    out = repo_path("storage/context_seed.sql")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{n}건 → {out}")


if __name__ == "__main__":
    main()
