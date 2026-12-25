"""데이터 파일을 읽어서 공통 레코드(Doc)와 표현 후보(LexEntry)로 바꾼다.

지원 형식 (자동 감지, --format 으로 강제 가능)
  - case    : 우리가 만드는 논란 사례 카드 (context_db/entries/cases_marketing.json)
  - lexicon : 표현 사전 (context_db/entries/lexicon_*.json)
  - kold    : KOLD (comment / OFF / GRP / OFF_span ...)
  - unsmile : Smilegate UnSmile (문장 + 카테고리별 0/1 컬럼)
  - kmhas   : K-MHaS (text + label[int])
  - kosbi   : NAVER KoSBi (context + sentence + label)
  - generic : 위에 해당 없으면 텍스트/카테고리 필드를 추정해서 읽음
파일 확장자: .json (리스트, {"data": [...]}, dict-of-lists), .jsonl, .csv, .tsv
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from s4_retrieve.taxonomy import KMHAS_LABELS, KMHAS_NAMES, UNSMILE_COLUMNS, map_category


@dataclass
class Doc:
    id: str
    kind: str  # "case" | "example"
    text: str  # 임베딩에 쓰는 텍스트
    categories: list[str]
    source: str
    label: str = "hate"  # hate | bias | safe
    extra: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


@dataclass
class LexEntry:
    term: str
    categories: list[str]
    meaning: str = ""
    variants: list[str] = field(default_factory=list)
    ambiguous: bool = False  # 일반 단어로도 쓰이는지 (예: '홍어'는 음식이기도 함)
    source: str = ""
    status: str = "seed"  # seed(사람이 넣음) | auto(데이터에서 자동 추출, 검수 필요)
    freq: int = 0

    def to_dict(self):
        return asdict(self)


# --------------------------------------------------------------------------
# 파일 읽기
# --------------------------------------------------------------------------


def read_records(path: str | Path) -> list[dict]:
    path = Path(path)
    suf = path.suffix.lower()
    if suf in (".csv", ".tsv"):
        delim = "\t" if suf == ".tsv" else ","
        with open(path, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f, delimiter=delim))
    text = path.read_text(encoding="utf-8-sig").strip()
    if suf == ".jsonl" or (text and text[0] == "{" and "\n{" in text and not text.rstrip().endswith("]")):
        try:
            return [json.loads(line) for line in text.splitlines() if line.strip()]
        except json.JSONDecodeError:
            pass
    data = json.loads(text)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("data", "rows", "items", "records", "train", "cases", "lexicon"):
            if isinstance(data.get(k), list):
                return data[k]
        # dict-of-lists (pandas to_json(orient="list") 같은 형태)
        vals = list(data.values())
        if vals and all(isinstance(v, list) for v in vals) and len({len(v) for v in vals}) == 1:
            keys = list(data.keys())
            return [dict(zip(keys, row, strict=True)) for row in zip(*vals, strict=True)]
        # dict-of-dicts (to_json(orient="index"))
        if vals and all(isinstance(v, dict) for v in vals):
            return [{"_key": k, **v} for k, v in data.items()]
        return [data]
    raise ValueError(f"{path}: 알 수 없는 JSON 구조")


def _keys(rec: dict) -> set[str]:
    return set(rec.keys())


def detect_format(records: list[dict]) -> str:
    if not records:
        return "generic"
    sample = records[: min(len(records), 20)]
    keys = set().union(*(_keys(r) for r in sample if isinstance(r, dict)))
    if keys & {"term", "표현"}:
        return "lexicon"
    if keys & {"문제요소", "problem", "사례명", "case_title", "issue"}:
        return "case"
    if "comment" in keys and keys & {"OFF", "off", "offensiveness", "GRP", "grp", "annotations"}:
        return "kold"
    if "문장" in keys and keys & set(UNSMILE_COLUMNS):
        return "unsmile"
    if keys & {"sentence"} and keys & {"context"}:
        return "kosbi"
    if keys & {"text", "document"} and "label" in keys:
        lab = next((r.get("label") for r in sample if r.get("label") is not None), None)
        if isinstance(lab, (list, int)) or (isinstance(lab, str) and re.fullmatch(r"[\d,\s\[\]]+", lab)):
            return "kmhas"
    return "generic"


# --------------------------------------------------------------------------
# 형식별 파서
# --------------------------------------------------------------------------


def _first(rec: dict, names: list[str], default=None):
    for n in names:
        if n in rec and rec[n] not in (None, ""):
            return rec[n]
    return default


def _truthy(v) -> bool:
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    s = str(v).strip().lower()
    return s in {"1", "true", "yes", "y", "t", "1.0", "unsafe", "hate", "offensive"}


def _as_list(v):
    if v is None or v == "":
        return []
    if isinstance(v, list):
        return v
    if isinstance(v, str):
        s = v.strip()
        if s.startswith("["):
            try:
                return json.loads(s.replace("'", '"'))
            except json.JSONDecodeError:
                pass
        return [x for x in re.split(r"[,&|/]\s*", s) if x] if any(c in s for c in ",&|") else [s]
    return [v]


def parse_case(records, source):
    docs = []
    for i, r in enumerate(records):
        title = _first(r, ["사례명", "case_title", "title", "제목"], "")
        problem = _first(r, ["문제요소", "problem", "issue"], "")
        kind_ = _first(r, ["유형", "type"], "")
        kws = _as_list(_first(r, ["관련 키워드", "관련키워드", "keywords", "키워드"], []))
        cats = map_category(_as_list(_first(r, ["카테고리", "categories", "category"], [])))
        issuer = _first(r, ["발행주체", "issuer"], "")
        result = _first(r, ["결과", "outcome", "result"], "")
        url = _first(r, ["출처", "url", "source_url", "link"], "")
        desc = _first(r, ["설명", "description", "내용", "요약", "summary"], "")
        text = " / ".join(x for x in [title, problem, desc, kind_, " ".join(map(str, kws))] if x)
        docs.append(
            Doc(
                id=f"case:{r.get('id') or f'{source}-{i}'}",
                kind="case",
                text=text,
                categories=cats,
                source=source,
                label="hate",
                extra={
                    "사례명": title,
                    "문제요소": problem,
                    "설명": desc,
                    "유형": kind_,
                    "관련 키워드": kws,
                    "발행주체": issuer,
                    "결과": result,
                    "출처": url,
                    "날짜": str(_first(r, ["날짜", "date"], "")),  # 논란이 발생한 날 (기록용)
                    "기념일": str(
                        _first(r, ["기념일", "anniversary", "기념일/기간"], "")
                    ),  # 게시일 매칭용 (예: 05-18, 08-13~08-16)
                    "출처확인": r.get("출처확인"),  # 2.0에서 원문을 열어 맞춰 본 날
                    "국가": [str(c).upper() for c in _as_list(_first(r, ["국가", "country", "countries"], []))],
                },
            )
        )
    return docs, []


def parse_lexicon(records, source):
    lex = []
    for r in records:
        term = str(_first(r, ["term", "표현"], "")).strip()
        if not term:
            continue
        lex.append(
            LexEntry(
                term=term,
                categories=map_category(
                    _as_list(_first(r, ["categories", "category", "카테고리", "대상 카테고리"], []))
                ),
                meaning=str(_first(r, ["meaning", "의미", "설명"], "")),
                variants=[str(v) for v in _as_list(_first(r, ["variants", "변형", "변형 표기"], []))],
                ambiguous=_truthy(_first(r, ["ambiguous", "중의적", "일반어"], False)),
                source=str(_first(r, ["source", "출처"], source)),
                status=str(_first(r, ["status"], "seed")),
            )
        )
    return [], lex


def parse_kold(records, source):
    docs, lex = [], []
    for i, r in enumerate(records):
        text = _first(r, ["comment", "text"], "")
        if not text:
            continue
        off = _first(r, ["OFF", "off", "offensiveness"], None)
        grp = _first(r, ["GRP", "grp", "target_group"], None)
        # 원본 annotations 만 있는 경우: 다수결
        anns = r.get("annotations") or r.get("raw_annotations")
        if off is None and isinstance(anns, list) and anns:
            votes = [_truthy(a.get("offensiveness")) for a in anns if isinstance(a, dict)]
            off = sum(votes) > len(votes) / 2
            if grp is None:
                grp = [
                    g for a in anns if isinstance(a, dict) for gg in (a.get("target_group") or []) for g in _as_list(gg)
                ]
        if not _truthy(off):
            continue
        # 집단을 겨냥한 공격만 사용 (개인 대상·대상 없음은 집단 비하가 아니므로 제외)
        tgt = _first(r, ["TGT", "tgt", "target"], None)
        if tgt is not None and "group" not in str(tgt).lower():
            continue
        cats = map_category(_as_list(grp))
        if not cats:
            continue
        title = _first(r, ["title"], "")
        docs.append(
            Doc(
                id=f"{source}:{_first(r, ['guid', 'id'], i)}",
                kind="example",
                text=str(text),
                categories=cats,
                source=source,
                label="hate",
                extra={"title": title, "group_raw": grp},
            )
        )
        # 공격 표현 span → 표현 후보
        spans = _as_list(_first(r, ["OFF_span", "off_span"], []))
        if not spans and isinstance(anns, list):
            for a in anns:
                if not isinstance(a, dict):
                    continue
                for s, e in zip(a.get("off_start_idx") or [], a.get("off_end_idx") or [], strict=False):
                    try:
                        spans.append(str(text)[int(s) : int(e)])
                    except (TypeError, ValueError):
                        pass
        for sp in spans:
            sp = str(sp).strip()
            if 2 <= len(sp) <= 12:
                lex.append(LexEntry(term=sp, categories=cats, source=source, status="auto", freq=1))
    return docs, lex


def parse_unsmile(records, source):
    docs = []
    for i, r in enumerate(records):
        text = r.get("문장", "")
        cats = []
        for col, cat in UNSMILE_COLUMNS.items():
            if _truthy(r.get(col)) and cat not in cats:
                cats.append(cat)
        if not cats or not text:
            continue
        docs.append(
            Doc(id=f"{source}:{i}", kind="example", text=str(text), categories=cats, source=source, label="hate")
        )
    return docs, []


def parse_kmhas(records, source):
    docs = []
    for i, r in enumerate(records):
        text = _first(r, ["text", "document"], "")
        cats = []
        for label in _as_list(r.get("label")):
            if isinstance(label, str) and label.strip().isdigit():
                label = int(label.strip())
            c = KMHAS_LABELS.get(label) if isinstance(label, int) else KMHAS_NAMES.get(str(label).strip().lower())
            if c and c not in cats:
                cats.append(c)
        if not cats or not text:
            continue
        docs.append(
            Doc(id=f"{source}:{i}", kind="example", text=str(text), categories=cats, source=source, label="hate")
        )
    return docs, []


def parse_kosbi(records, source):
    docs = []
    for i, r in enumerate(records):
        sent = _first(r, ["sentence"], "")
        lab = _first(r, ["sentence_label", "label"], "")
        if not sent or "unsafe" not in str(lab).lower():
            continue
        # 카테고리/대상 집단 필드 이름이 버전마다 달라서 후보를 넓게 본다
        cat_raw = _first(
            r,
            [
                "category",
                "categories",
                "target_category",
                "demographic_category",
                "target_group",
                "group",
                "demographic_group",
                "target",
            ],
            "",
        )
        cats = map_category(cat_raw) or ["기타혐오"]
        docs.append(
            Doc(
                id=f"{source}:{i}",
                kind="example",
                text=str(sent),
                categories=cats,
                source=source,
                label="bias",
                extra={
                    "context": _first(r, ["context"], ""),
                    "group_raw": cat_raw,
                    "sub_label": _first(r, ["sentence_sub_label"], ""),
                },
            )
        )
    return docs, []


def parse_generic(records, source):
    docs = []
    for i, r in enumerate(records):
        if not isinstance(r, dict):
            continue
        text = _first(r, ["text", "sentence", "comment", "문장", "document", "content", "내용"], "")
        if not text:
            continue
        lab = _first(r, ["label", "hate", "offensive", "is_hate"], None)
        if lab is not None and not _truthy(lab) and not isinstance(lab, (list, str)):
            continue
        cats = map_category(_first(r, ["category", "categories", "카테고리", "target", "target_group", "group"], None))
        if not cats:
            continue
        lab_s = str(lab).strip().lower() if isinstance(lab, str) else ""
        docs.append(
            Doc(
                id=f"{source}:{i}",
                kind="example",
                text=str(text),
                categories=cats,
                source=source,
                label="bias" if lab_s == "bias" else "hate",
                extra={"url": _first(r, ["url", "출처", "link"], ""), "date": _first(r, ["date", "날짜"], "")},
            )
        )
    return docs, []


PARSERS = {
    "case": parse_case,
    "lexicon": parse_lexicon,
    "kold": parse_kold,
    "unsmile": parse_unsmile,
    "kmhas": parse_kmhas,
    "kosbi": parse_kosbi,
    "generic": parse_generic,
}


def load_file(path, fmt: str | None = None):
    """파일 하나 → (docs, lexicon_entries, 감지된 형식)"""
    records = read_records(path)
    fmt = fmt or detect_format(records)
    source = Path(path).stem
    docs, lex = PARSERS[fmt](records, source)
    return docs, lex, fmt
