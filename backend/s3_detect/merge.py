"""③ 탐지 — 이주호: 후보 합치기

두 경로(전체 점검 · 한국 특화)가 같은 요소를 찾았으면 하나로 합치고, 어느 경로가 찾았는지 남긴다.
- 둘 다 bbox 가 있으면: 같은 분류이고 겹치는 정도(IoU)가 기준 이상이면 같은 요소
- 글자 요소면: 공백·특수문자를 뺀 글자가 같으면 같은 요소
"""
from __future__ import annotations

import re

from shared.schemas.candidates import Candidate, Category

IOU_SAME = 0.4


def iou(a: list[int] | None, b: list[int] | None) -> float:
    if not a or not b:
        return 0.0
    y0, x0 = max(a[0], b[0]), max(a[1], b[1])
    y1, x1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, y1 - y0) * max(0, x1 - x0)
    area = lambda r: max(0, r[2] - r[0]) * max(0, r[3] - r[1])
    union = area(a) + area(b) - inter
    return inter / union if union else 0.0


def _norm_text(t: str | None) -> str:
    return re.sub(r"[\s\W_]+", "", t or "")


def _same(a: Candidate, b: Candidate) -> bool:
    if a.page != b.page:
        return False
    ta, tb = _norm_text(a.text), _norm_text(b.text)
    if ta and tb and (ta == tb or ta in tb or tb in ta):
        return True
    return a.category == b.category and iou(a.bbox, b.bbox) >= IOU_SAME


def _union(xs: list, ys: list) -> list:
    return list(dict.fromkeys([*xs, *ys]))


def merge(groups: list[list[Candidate]]) -> list[Candidate]:
    """경로별 후보 목록 → 합친 목록. 앞 그룹(전체 점검)의 묘사를 기본으로 쓴다."""
    out: list[Candidate] = []
    for group in groups:
        for c in group:
            hit = next((o for o in out if _same(o, c)), None)
            if hit is None:
                out.append(c.model_copy(deep=True))
                continue
            hit.sources = _union(hit.sources, c.sources)
            hit.search_hints = _union(hit.search_hints, c.search_hints)
            hit.small_detail = hit.small_detail or c.small_detail
            hit.certain = hit.certain and c.certain       # 한쪽이라도 불확실하면 불확실
            if hit.bbox is None:
                hit.bbox = c.bbox
            if not hit.text and c.text:
                hit.text = c.text
            if hit.category == Category.other and c.category != Category.other:
                hit.category = c.category
    return out
