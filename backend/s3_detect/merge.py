"""③ 탐지 — 이주호: 후보 합치기

두 경로(전체 점검 · 한국 특화)가 같은 요소를 찾았으면 하나로 합치고, 어느 경로가 찾았는지 남긴다.
- 둘 다 bbox 가 있으면: 같은 분류이고 겹치는 정도(IoU)가 기준 이상이거나, 중심이 가깝고 크기가 비슷하면 같은 요소
- 글자 요소면: 공백·특수문자를 뺀 글자가 같으면 같은 요소
"""

from __future__ import annotations

import re

from shared.schemas.candidates import Candidate, Category

IOU_SAME = 0.4
CENTER_NEAR = 60  # 0~1000 기준


def iou(a: list[int] | None, b: list[int] | None) -> float:
    if not a or not b:
        return 0.0
    y0, x0 = max(a[0], b[0]), max(a[1], b[1])
    y1, x1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, y1 - y0) * max(0, x1 - x0)

    def area(r):
        return max(0, r[2] - r[0]) * max(0, r[3] - r[1])

    union = area(a) + area(b) - inter
    return inter / union if union else 0.0


def _norm_text(t: str | None) -> str:
    return re.sub(r"[\s\W_]+", "", t or "")


def _same(a: Candidate, b: Candidate) -> bool:
    if a.page != b.page:
        return False
    other_path = not set(a.sources) & set(b.sources)  # 다른 경로(모델)에서 나온 후보끼리인가
    ta, tb = _norm_text(a.text), _norm_text(b.text)
    if ta and tb:
        short = min(len(ta), len(tb))
        same_text = ta == tb or (short >= 3 and (ta in tb or tb in ta))  # "5" ⊂ "518" 같은 우연 일치 제외
        if same_text and _same_place(a.bbox, b.bbox, other_path):
            return True
    if a.category != b.category:
        return False
    # 중심 근접 규칙은 모델 간 좌표 흔들림 보정용. 같은 모델이 나눠 낸 이웃 요소에는 쓰지 않는다
    return iou(a.bbox, b.bbox) >= IOU_SAME or (other_path and _near(a.bbox, b.bbox))


def _same_place(a: list[int] | None, b: list[int] | None, other_path: bool) -> bool:
    """글자가 같아도 다른 자리에 있으면 다른 요소 (같은 문구가 두 번 찍힌 경우). 위치를 모르면 같다고 본다."""
    if not a or not b:
        return True
    return iou(a, b) > 0 or (other_path and _near(a, b))


def _near(a: list[int] | None, b: list[int] | None) -> bool:
    """중심이 가깝고 크기가 비슷하면 같은 요소. EXAONE bbox 는 세로로 ~50 어긋나서 작은 요소는 IoU 가 0이 된다
    (합성 포스터 깃발: Carbon [916,874,956,950] vs EXAONE [863,870,913,956])."""
    if not a or not b:
        return False

    def cy(r):
        return (r[0] + r[2]) / 2

    def cx(r):
        return (r[1] + r[3]) / 2

    if abs(cy(a) - cy(b)) > CENTER_NEAR or abs(cx(a) - cx(b)) > CENTER_NEAR:
        return False
    ha, hb, wa, wb = a[2] - a[0], b[2] - b[0], a[3] - a[1], b[3] - b[1]
    return min(ha, hb) * 2 >= max(ha, hb) and min(wa, wb) * 2 >= max(wa, wb)  # 크기 2배 이내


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
            hit.certain = hit.certain and c.certain  # 한쪽이라도 불확실하면 불확실
            if hit.bbox is None:
                hit.bbox = c.bbox
            if not hit.text and c.text:
                hit.text = c.text
            if hit.category == Category.other and c.category != Category.other:
                hit.category = c.category
    return out
