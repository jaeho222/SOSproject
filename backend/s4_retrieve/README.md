# ④ 맥락 검색 (s4_retrieve) — 전재호

OCR 글자, 마케팅 문구, ③ 탐지 후보 설명을 받아 **표현 사전 · 논란 사례 · 기념일 · 혐오 예시 문장**에서 근거를 찾아 JSON으로 돌려준다. ⑤ `judge()`는 이 출력을 그대로 받는다.

```python
from s4_retrieve.retrieve import retrieve      # backend 폴더에서

evidence = retrieve({
    "text": "5월 한정! 탱크데이 텀블러",              # (선택) 문구 = copy_text
    "ocr_texts": ["홍어 택배 특가"],                  # 이미지 속 글자
    "candidates": detect_output["candidates"],       # ③ 출력 그대로 (description·text 만 사용)
    "post_date": "2026-05-17",                       # (선택) = date
    "target_country": "KR",                          # (선택) = country
})
# {"evidence": [{"id", "kind", "category", "text", "source", "score", "matched_from", ...}], "category_vote": {...}}
```

② 전처리 결과에서 OCR 글자를 꺼낼 때는 `ocr_texts_from(run_document_ocr(...))` — 줄마다 따로 검색된다.

`kind`: `lexicon`(표현 사전) / `case`(논란 사례) / `calendar`(기념일) / `example`(혐오 예시 문장)
`matched_from`: 어느 입력에서 걸렸는지 — `copy`, `ocr_0`, 후보 id, `date`, `lexicon`

## 처음 한 번

```bash
pip install -r backend/s4_retrieve/requirements.txt
```

원본 데이터셋을 `storage/datasets/` 에 넣는다 (git 제외).

| 데이터셋 | 파일 | 받는 곳 |
| --- | --- | --- |
| KOLD | `kold_v1.json` | github.com/boychaboy/KOLD `data/` |
| UnSmile | `unsmile_train_v1.0.tsv`, `unsmile_valid_v1.0.tsv` | github.com/smilegate-ai/korean_unsmile_dataset |
| KoSBi | `kosbi_v2_train.json`, `kosbi_v2_valid.json`, `kosbi_v2_test.json` | github.com/naver-ai/korean-safety-benchmarks `data/KoSBi/` |

## 인덱스 만들기

```bash
cd backend
python -m s4_retrieve.context_db.build_index --device cuda    # GPU 없으면 --device 빼기 (CPU 약 1시간, GPU 약 3분)
```

결과는 `storage/rag_index/` (`.env` 의 `RAG_INDEX`). `context_db/entries/` 를 고치면 다시 빌드한다.
NVIDIA GPU가 있는데 `torch.cuda.is_available()` 이 False 면 CUDA 버전 PyTorch를 깐다:
`pip install torch --index-url https://download.pytorch.org/whl/cu128 --force-reinstall --no-deps`

## 검색 규칙

| 근거 | 무엇으로 찾나 | 대상 입력 |
| --- | --- | --- |
| 표현 사전 | 글자 매칭 (띄어쓰기·특수문자 끼움, 초성 변형까지) | 문구 · OCR · 후보 글자 · 후보 설명 |
| 논란 사례 | 벡터 검색, 입력마다 상위 3개 중 점수 ≥ 0.50 이고 1위와 차이 ≤ 0.10 | 문구 · OCR · 후보 글자 · 후보 설명 |
| 〃 | 사전에 걸린 표현이 사례 `관련 키워드`에 있으면 포함 (`matched_from: lexicon`) | |
| 〃 · 기념일 | 게시일 ±3일 안에 사례 `기념일` / `calendar.json` 날짜가 있으면 포함 (`matched_from: date`) | 게시일 |
| 혐오 예시 문장 | 표현 사전에 걸린 입력만, 그 표현이 들어간 문장만 | 문구 · OCR · 후보 글자 |

- 평범한 광고 문구 40개로 확인했을 때 근거가 하나도 붙지 않도록 맞춘 값이다. 사례를 많이 추가하면 `python -m s4_retrieve.rag.calibrate` 로 다시 확인한다.
- payload 의 `case_min_score`, `case_margin`, `k_cases`, `k_examples`, `date_window_days` 로 바꿀 수 있다.
- `ambiguous: true` 인 사전 표현은 일반어로도 쓰여 문맥 확인이 필요하다 (예: 홍어, 미친, 쓰레기).

## context_db/

- `entries/*.json` — 사례 카드, 표현 사전. **여기에 추가한다.** 파일 하나에 여러 항목(리스트).
- `calendar.json` — 기념일 달력 (`날짜` `05-18`, `이름`, `설명`, `카테고리`, `국가`)

사례 카드 (필수: `문제요소`)
`사례명, 발행주체, 카테고리, 문제요소, 설명, 유형, 관련 키워드, 결과, 날짜, 기념일, 국가, 출처`
- `날짜`: 논란 발생일 (기록용) / `기념일`: 매년 반복되는 날 `05-18`, `08-13~08-16` (게시일 매칭용) / `국가`: `["KR"]`, 비우면 전 국가 공통

표현 사전 (필수: `표현`)
`표현, 카테고리, 의미, 변형, 중의적, 출처`

## 점검 도구 (backend 폴더에서)

```bash
python -m s4_retrieve.try_image 포스터.png --date 2026-05-17                                          # ② 전처리·OCR → ④ 검색 (③ 없이)
python -m s4_retrieve.rag.cli inspect ../storage/datasets/* s4_retrieve/context_db/entries/*.json   # 파일 형식·변환 확인
python -m s4_retrieve.rag.cli run payload.json                                                     # retrieve() 그대로 실행
python -m s4_retrieve.rag.calibrate                                                                # 사례 기준선 점검
python -m pytest s4_retrieve -q
```


## Supabase 로 사례·표현 사전·기념일 관리하기

항목이 계속 늘어나므로 JSON 파일 대신 Supabase 표(`context_entries`)에서 읽을 수 있다. 검색 때 조회하고(`SUPABASE_CACHE_SEC`, 기본 20초 재사용) 바뀐 항목은 인덱스를 다시 빌드하지 않고 바로 반영된다. 예시 문장(KOLD·KoSBi·UnSmile)은 계속 로컬 인덱스를 쓴다.

1. Supabase 대시보드 → SQL Editor 에서 `context_db/supabase_schema.sql` 을 실행해 표를 만든다.
2. `python -m s4_retrieve.context_db.to_sql` 로 `storage/context_seed.sql` 을 만들어 SQL Editor 에 붙여 넣고 실행한다 (기존 JSON 65건이 올라간다).
3. 저장소 루트 `.env` 에 `SUPABASE_URL`, `SUPABASE_KEY`(anon 키) 를 넣는다. `.env` 는 git 에 올라가지 않는다.
4. 항목 추가: Table Editor 에서 행을 추가하고 `kind`(case / lexicon / calendar), `key`(중복 안 되는 이름), `data`(JSON 한 건)를 채운다. 지우지 말고 `enabled` 를 끄면 검색에서만 빠진다.

- 키가 없거나 DB 가 안 될 때, 해당 종류의 행이 0건일 때는 인덱스에 든 로컬 항목으로 검색을 계속한다. DB 항목이 있는 종류는 DB 가 로컬을 대체한다.
- 반영 여부는 서버 로그(`Supabase 반영: 사례 N, 표현 N, 기념일 N`)와 `/health` 로 확인한다.
