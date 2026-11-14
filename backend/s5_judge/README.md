# ⑤ 판결·검증 (s5_judge) — 장건희

탐지 후보(③) + RAG 근거(④) + 게시 정보(①)를 받아 Claude Opus 5.5로 판결하고, 코드로 근거를 검증해 `Verdict`를 만든다.

```python
from s5_judge.judge import JudgeMeta, judge

verdict = judge(
    JudgeMeta(upload_id="u1", text="문구", post_date="2026-05-18", channel="SNS",
              target_country="KR", image_paths=["storage/u1/page0_small.png"]),
    candidates,   # shared.schemas.candidates.Candidates
    evidence,     # shared.schemas.evidence.Evidence
)
```

## 파일

| 파일 | 역할 |
| --- | --- |
| `judge.py` | 요청 조립(이미지·확대 조각·게시 정보·후보·근거) → Opus 호출 → verify |
| `verify.py` | 모델 없이 규칙으로 검사: 근거 ID 검증, 후보 ID 검증·bbox 첨부, 채널 가중, 종합 판정 |
| `clients/claude.py` | Opus 5.5 호출. 구조화 출력 + 서버 측 fallback + 거절 처리 |
| `prompts/judge.md` | 판결 시스템 프롬프트 |
| `run_sample.py` | 픽스처를 실제 API로 돌려 보기 (요금 발생) |
| `tests/` | 단위 테스트 (API 호출 없음) |

## 정해 둔 규칙

- **근거 없는 경고는 '위험 후보'가 될 수 없다.** 판결이 인용한 근거 ID가 ④ 검색 결과에 없으면 '추가 검토 필요'로 내린다.
- **판결 실패는 절대 '특이 위험 미발견'으로 넘어가지 않는다.** 모델 거절·출력 잘림은 '추가 검토 필요'.
- **되돌리기 어려운 채널**(현수막·인쇄·방송·옥외·버스·지하철·전광판·TV·라디오·포장)은 검증된 항목의 위험도를 한 단계 올린다.
- Opus 5.5는 thinking을 끌 수 없고 `effort` 기본값이 `medium`이다. `.env`의 `JUDGE_EFFORT`로 바꾼다.
- Opus 5.5는 `tool_choice` 강제 호출이 400이라 구조화 출력(`output_config.format`)으로 JSON을 받는다.

## 다른 단계와 맞출 것 (공용 스키마 초안)

`verdict.py`는 ⑤가 정하는 형식이다. `candidates.py`, `evidence.py`는 ⑤가 쓰기 위해 넣은 **제안 초안**이고 각 단계 담당이 확정한다.
- ③ 탐지(이주호): 후보는 `id`·`source`·`desc` 필수. `bbox`는 0~1 정규화 `[x1, y1, x2, y2]`, 확대 조각은 `crop_path`에
- ④ 검색(전재호): `feat/rag`의 `Retriever.retrieve_json()` 출력을 그대로 받는다 → `Evidence(**retriever.retrieve_json(payload))`
- ⑥ 결재: `Verdict.findings[].problem`이 결재자용 한 줄, `bboxes`가 화면 표시 위치, `evidence[].source`가 출처 링크

## 실행

```bash
# 저장소 루트에서 한 번 (.env.example을 .env로 복사하고 ANTHROPIC_API_KEY 채우기)
python -m venv .venv
.venv\Scripts\pip install -r backend\s5_judge\requirements.txt

# backend 폴더에서
..\.venv\Scripts\python -m pytest s5_judge -q
..\.venv\Scripts\python -m s5_judge.run_sample tankday
```
