# ⑤ 판결·검증 (s5_judge) — 장건희

탐지 후보(③) + RAG 근거(④) + 게시 정보(①)를 받아 Claude Opus 5.5로 판결하고, 코드로 근거를 검증해 `Verdict`를 만든다.

```python
from s5_judge.judge import JudgeMeta, judge

verdict = judge(
    JudgeMeta(upload_id="u1", text="문구", post_date="2026-05-18", channel="SNS",
              target_country="KR", image_paths=["storage/u1/page0_small.png"]),
    detect_output,     # ③ 탐지 출력 dict 그대로 ({"request_id", "candidates": [...]})
    retrieve_output,   # ④ retriever.retrieve_json(...) 출력 dict 그대로
)
```

`judge()`는 어떤 실패에도 예외를 던지지 않는다. 실패하면 `overall="추가 검토 필요"`와 사유(`notes`)를 담은 `Verdict`를 돌려준다.

**앞 단계 응답 형식 검사** (`inputs.py`): 검색 실패를 "근거 0건 → 특이 위험 미발견"으로 읽지 않기 위해 모델 호출 전에 확인한다.
- ④ 검색: `{"evidence": [...]}` 형식만 받는다. `None`, `{"error": ...}`, `evidence` 키 없음(예: `/retrieve` 응답), 배열 아님 → '추가 검토 필요'. 정상적인 빈 결과 `{"evidence": []}`는 근거 0건.
- ③ 탐지: `None`은 탐지를 거치지 않은 자료(문구만)로 보고 후보 0개. 단, **이미지 자료(`image_paths`)인데 `None`이면 탐지 실패일 수 있어 '추가 검토 필요'**. dict인데 `candidates` 키가 없거나, 항목에 `id`가 없거나, bbox·OCR 타입이 틀리면 '추가 검토 필요'.
- OCR 글자는 `ocr_texts`(목록) 또는 `ocr_text`(문자열) 모두 받는다. 문자열을 글자 단위로 쪼개지 않는다.
- `"error": null`처럼 비어 있는 오류 값은 정상 응답으로 본다.

## 파일

| 파일 | 역할 |
| --- | --- |
| `judge.py` | 요청 조립(이미지·확대 조각·게시 정보·후보·근거) → Opus 호출 → verify. 모든 실패를 '추가 검토 필요'로 |
| `verify.py` | 모델 없이 규칙으로 검사: 근거 ID 검증, 후보 ID 검증·위치 첨부, 채널 가중, 종합 판정, 요약 보정 |
| `inputs.py` | ③·④ 출력을 ⑤ 내부 형식으로 바꾸는 곳. 단계 간 형식이 확정되면 여기만 고친다 |
| `clients/claude.py` | Opus 5.5 호출. 구조화 출력 + 서버 측 fallback + 거절·잘림·해석 실패 처리 |
| `prompts/judge.md` | 판결 시스템 프롬프트 |
| `run_sample.py` | 픽스처를 실제 API로 돌려 보기 (요금 발생) |
| `tests/` | 단위 테스트 43개 (API 호출 없음) |

## 정해 둔 규칙

- **인용한 근거 ID가 모두 검색 결과에 있어야 '위험 후보'.** 없는 ID가 하나라도 섞이거나 인용이 비면 '추가 검토 필요'.
- **판결 실패는 절대 '특이 위험 미발견'으로 넘어가지 않는다.** 거절·잘림·타임아웃·연결 실패·JSON 해석 실패 모두 '추가 검토 필요'.
- **결재자 요약 보정:** 검증 때문에 종합 판정이 모델 결론과 달라지면 요약을 코드가 다시 쓴다(모델 원래 요약은 `notes`에). 일부 항목만 내려가면 요약에 그 사실을 덧붙인다.
- **채널 가중은 정확히 일치할 때만:** `현수막`, `인쇄물`, `옥외광고`, `대중교통광고`, `전광판`, `TV`, `라디오`, `포장재`면 검증된 항목의 위험도를 한 단계 올린다. 목록에 없는 채널 값은 가중하지 않고 `notes`에 남긴다. **[제안] 채널 선택지는 ① 입력과 확정 필요.**
- **위치:** `Finding.locations`에 `{candidate_id, page, bbox}`. bbox가 없어도 페이지는 남긴다. bbox는 ③ 형식 그대로(`[위, 왼, 아래, 오른]`, 0~1000) 넘긴다.
- **모델 기록:** `Verdict.model`은 실제로 응답한 모델 (fallback이 돌면 설정값과 다름). 실패해도 마찬가지.
- Opus 5.5는 thinking을 끌 수 없고 `effort` 기본값이 `medium`이다. `.env`의 `JUDGE_EFFORT`로 바꾼다.
- Opus 5.5는 `tool_choice` 강제 호출이 400이라 구조화 출력(`output_config.format`)으로 JSON을 받는다.

## 다른 단계와 맞출 것

- `shared/schemas/verdict.py`만 ⑤가 정한다. `candidates.py`(③), `evidence.py`(④)는 각 담당이 정하고, ⑤는 `inputs.py`에서 받아 쓴다.
- ③ 탐지: 지금은 PR #2 리뷰에 적힌 `feat/detect` 형식(`candidates`, `description`, `sources`, `request_id`)을 기준으로 읽는다. `desc`/`source`/`items`도 받는다.
- ④ 검색: `feat/rag`의 `Retriever.retrieve_json()` 출력을 그대로 받는다.
- ⑥ 결재: `findings[].problem`이 결재자용 한 줄, `locations`가 화면 표시 위치, `evidence[].source`가 출처 링크.

## 실행

```bash
# 저장소 루트에서 한 번 (.env.example을 .env로 복사하고 ANTHROPIC_API_KEY 채우기)
python -m venv .venv
.venv\Scripts\pip install -r backend\s5_judge\requirements.txt

# backend 폴더에서
..\.venv\Scripts\python -m pytest s5_judge -q
..\.venv\Scripts\python -m s5_judge.run_sample tankday
```
