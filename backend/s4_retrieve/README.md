# ④ 맥락 검색 (s4_retrieve)

공모전 담당: 전재호

이미지 속 글자, 마케팅 문구, ③ 탐지 결과를 받아 표현 사전·논란 사례·기념일에서 근거를 찾는다. 찾는 규칙은 `retriever.py` 맨 위 표에 있다.

```python
retrieve(
    session,
    {
        "text": "5월 한정! 탱크데이 텀블러",
        "ocr_texts": ["책상에 탁!"],
        "candidates": [...],  # ③ 출력 그대로
        "post_date": "2027-05-17",
        "target_country": "KR",
    },
    embedder,
)
# {"evidence": [{"id", "kind", "text", "source", "matched_from", ...}], "category_vote": {...}, "warnings": []}
```

`matched_from`은 어디에서 걸렸는지다. `copy`(문구), `ocr_0`, 후보 id, `date`(게시일), `lexicon`(사전 표현이 사례의 관련 키워드에 있음).

## 항목 추가

1. `context_db/entries/*.json`이나 `context_db/calendar.json`에 적는다. 사례는 `id`와 `출처`가 있어야 하고, 기사에서 확인되는 사실만 중립적으로 쓴다.
2. 원문을 직접 확인했으면 `출처확인`에 날짜를 적는다.
3. `python -m s4_retrieve.load`로 DB에 넣는다. 검색은 다음 요청부터 바뀐다.
4. `python -m evals.retrieval`로 오탐이 늘지 않았는지 본다.

## 혐오 예시 문장 (선택)

KOLD, UnSmile, KoSBi를 각 저장소에서 내려받아 `python -m s4_retrieve.load <파일들>`로 넣는다. 배포 조건이 데이터셋마다 달라 이 저장소에는 넣지 않았다. 사전에 걸린 표현이 실제로 들어간 문장만 참고 자료로 붙는다.

표현 사전은 검수에만 쓴다. API는 카테고리별 개수만 내보내고, 표현은 문서에서 걸렸을 때만 그 문서에 보인다.
