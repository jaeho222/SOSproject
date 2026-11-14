"""표현 사전: 문구/OCR 결과에서 비하 표현을 찾아낸다.

- 띄어쓰기·특수문자·숫자를 끼워 넣은 변형(예: '홍.어', '홍 어', '홍1어')도 잡는다.
- 초성만 쓴 표기(예: 'ㅎㅇ')는 입력에 초성 덩어리가 있을 때만 비교한다.
- ambiguous=True 인 표현(일반 단어로도 쓰이는 것)은 '맥락 확인 필요'로 표시해서
  최종 판단은 VLM에 넘긴다. (예: 수산물 광고의 '홍어'는 문제 없음)
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

from .loaders import LexEntry

_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_SEP = r"[\s\W_\d]{0,5}"   # 글자 사이에 끼워 넣는 구분자 허용 (최대 5자)


def chosung(s: str) -> str:
    out = []
    for ch in s:
        code = ord(ch) - 0xAC00
        if 0 <= code < 11172:
            out.append(_CHO[code // 588])
        elif ch in _CHO:
            out.append(ch)
    return "".join(out)


_NUM_SEP = r"[\s.·ㆍ\-]?"   # 숫자 표현('625')은 '6.25', '6·25', '6 2 5'만 허용


def _pattern(term: str) -> re.Pattern:
    chars = [c for c in term if not c.isspace()]
    if chars and all(c.isdigit() for c in chars):
        # 숫자만으로 된 표현은 가격·수량('6,250원', '62% 5일', 'S26 25%')에 걸리지 않도록
        # 앞뒤가 숫자가 아니어야 하고, 사이에는 점·가운뎃점·공백·하이픈 하나만 허용한다
        return re.compile(r"(?<!\d)" + _NUM_SEP.join(chars) + r"(?!\d)")
    return re.compile(_SEP.join(re.escape(c) for c in chars), re.IGNORECASE)


_WORD = re.compile(r"[가-힣A-Za-z0-9]")
_EXC_PATH = Path(__file__).resolve().parents[1] / "context_db" / "lexicon_exceptions.json"


def _load_exceptions() -> dict[str, list[str]]:
    try:
        data = json.loads(_EXC_PATH.read_text(encoding="utf-8"))
        return {k: list(v) for k, v in data.items() if not k.startswith("_")}
    except (OSError, ValueError):
        return {}


def _in_word(text: str, s: int, t: int) -> bool:
    return (s > 0 and bool(_WORD.match(text[s - 1]))) or (t < len(text) and bool(_WORD.match(text[t])))


class Lexicon:
    def __init__(self, entries: list[LexEntry]):
        self.entries = entries
        self.exceptions = _load_exceptions()
        self._compiled = []
        for e in entries:
            forms = [e.term] + [v for v in e.variants if v]
            for f in dict.fromkeys(forms):
                f = unicodedata.normalize("NFC", f.strip())
                if len(f.replace(" ", "")) < 2:
                    continue
                self._compiled.append((e, f, _pattern(f), chosung(f)))

    # ------------------------------------------------------------------
    @classmethod
    def build(cls, seed: list[LexEntry], auto: list[LexEntry], min_freq: int = 3, max_auto: int = 3000):
        """seed(사람이 넣은 것) + auto(데이터에서 자동 추출)를 합친다.
        auto 는 같은 표현이 min_freq 번 이상 나온 것만 남긴다."""
        merged: dict[str, LexEntry] = {}
        for e in seed:
            merged[e.term] = e
        counts: dict[str, LexEntry] = {}
        for e in auto:
            k = e.term
            if k in counts:
                counts[k].freq += 1
                for c in e.categories:
                    if c not in counts[k].categories:
                        counts[k].categories.append(c)
            else:
                counts[k] = LexEntry(term=k, categories=list(e.categories), source=e.source,
                                     status="auto", freq=1)
        autos = sorted((e for e in counts.values() if e.freq >= min_freq and e.term not in merged),
                       key=lambda e: -e.freq)[:max_auto]
        for e in autos:
            # 여러 집단에 두루 쓰인 표현(미친, 역겹다 등)은 특정 집단 비하가 아니라 일반 욕설로 본다
            if len(e.categories) >= 3:
                e.categories = ["욕설"]
            # 자동 추출 표현은 검수 전이므로 단정하지 않고 맥락 확인 대상으로 둔다
            e.ambiguous = True
            merged[e.term] = e
        return cls(list(merged.values()))

    def save(self, path):
        Path(path).write_text(json.dumps([e.to_dict() for e in self.entries], ensure_ascii=False, indent=1),
                              encoding="utf-8")

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls([LexEntry(**d) for d in data])

    # ------------------------------------------------------------------
    def match(self, text: str) -> list[dict]:
        if not text:
            return []
        text = unicodedata.normalize("NFC", text)
        hits = []
        seen = set()
        for e, form, pat, _ in self._compiled:
            for m in pat.finditer(text):
                key = (e.term, m.start())
                if key in seen:
                    continue
                s_, t_ = m.start(), m.end()
                # 띄어쓰기를 건너 이어진 일치('보존 나만의'→'존나', '노 무료'→'노무')는
                # 일치 구간이 단어 경계에서 시작하고 끝날 때만 인정한다 ('탱 크 데 이' 같은 우회 표기는 잡힘)
                if re.search(r"\s", m.group(0)) and _in_word(text, s_, t_):
                    continue
                # 평범한 단어 속 우연한 일치('노무사', '한남동', '페미닌')는 제외
                if self._excepted(e.term, text, s_, t_):
                    continue
                seen.add(key)
                h = self._hit(e, form, m.group(0), s_, t_, "pattern")
                # 두 글자 표현이 더 긴 단어 안에 붙어 나오면 단정하지 않고 맥락 확인으로 돌린다
                if len(form.replace(" ", "")) <= 2 and _in_word(text, s_, t_):
                    h["ambiguous"] = True
                hits.append(h)
        # 초성 표기: 입력 안에 'ㅎㅇ' 같은 초성 덩어리가 있을 때만
        for m in re.finditer(r"[ㄱ-ㅎ]{2,}", text):
            run = m.group(0)
            for e, form, _, cho in self._compiled:
                if len(cho) >= 2 and cho == run and (e.term, m.start()) not in seen:
                    seen.add((e.term, m.start()))
                    hits.append(self._hit(e, form, run, m.start(), m.end(), "chosung"))
        # 더 긴 표현에 포함된 짧은 매치는 정리
        hits.sort(key=lambda h: (h["start"], -(h["end"] - h["start"])))
        out = []
        for h in hits:
            if any(o["start"] <= h["start"] and h["end"] <= o["end"] and o["term"] != h["term"]
                   and (o["end"] - o["start"]) > (h["end"] - h["start"]) for o in out):
                continue
            out.append(h)
        return out

    def match_tokens(self, tokens: list[str]) -> list[dict]:
        """OCR 결과처럼 글자가 조각으로 주어질 때, 두 단어 이상 표현의 단어가 모두 있으면 잡는다.
        OCR이 글자 크기 때문에 읽는 순서를 바꿔 줘도("탁 치니 … 억") 놓치지 않도록 어순은 따지지 않는다.
        단어 하나 전체가 조각과 정확히 같을 때만 인정해서 '1억' 같은 부분 일치는 걸러낸다."""
        norm = {re.sub(r"[^\w가-힣]", "", unicodedata.normalize("NFC", t)) for t in tokens}
        norm.discard("")
        hits, seen = [], set()
        for e, form, _, _ in self._compiled:
            words = [re.sub(r"[^\w가-힣]", "", w) for w in form.split()]
            if len(words) < 2 or e.term in seen:
                continue
            if all(w and w in norm for w in words):
                seen.add(e.term)
                hits.append(self._hit(e, form, " ".join(words), -1, -1, "tokens"))
        return hits

    def _excepted(self, term: str, text: str, s: int, t: int) -> bool:
        for w in self.exceptions.get(term, []):
            for m in re.finditer(re.escape(w), text):
                if m.start() <= s and t <= m.end():
                    return True
        return False

    @staticmethod
    def _hit(e: LexEntry, form, matched, s, t, how):
        return {
            "term": e.term, "matched": matched, "start": s, "end": t, "match_type": how,
            "categories": e.categories, "meaning": e.meaning, "ambiguous": e.ambiguous,
            "status": e.status, "source": e.source,
        }

    def stats(self):
        by = defaultdict(int)
        for e in self.entries:
            for c in e.categories or ["(없음)"]:
                by[c] += 1
        return {"total": len(self.entries),
                "seed": sum(e.status == "seed" for e in self.entries),
                "auto": sum(e.status == "auto" for e in self.entries),
                "by_category": dict(by)}
