# 마케팅 리스크 검증 RAG (Uni-DTHON)

파이프라인 3~5단계(VLM 1차 분석 → RAG 검색 → VLM 최종 판단)에서 **RAG 검색** 부분.
문구·OCR 텍스트·의심 요소를 넣으면 아래 세 가지를 돌려준다.

| 결과 | 내용 | 용도 |
|---|---|---|
| `lexicon_hits` | 표현 사전 매칭 (띄어쓰기·특수문자·숫자 끼워 넣기, 초성 표기도 잡음) | "홍.어", "ㅎㅇ" 같은 변형 탐지 |
| `similar_cases` | 비슷한 과거 논란 사례 카드 | 리포트의 "유사 사례" 근거 |
| `similar_examples` + `example_category_vote` | 의미가 비슷한 실제 혐오·편견 문장과 카테고리 분포 | 어떤 집단 비하로 읽힐지 |

`to_prompt_context()` 가 이걸 VLM 프롬프트에 바로 붙일 한국어 텍스트로 만들어 준다.

## 설치

```bash
pip install -r requirements.txt
```

## 1. 데이터 넣기

`data/` 폴더에 파일을 넣으면 형식을 자동으로 알아본다. (.json / .jsonl / .csv / .tsv)

| 형식 | 예시 | 비고 |
|---|---|---|
| case | `data/cases_sample.json` | 우리가 만드는 논란 사례 카드 |
| lexicon | `data/lexicon_seed.json` | 사람이 직접 넣는 표현 사전 |
| kold | KOLD json | 공격 표현 span → 표현 사전 자동 추출 |
| unsmile | UnSmile tsv/json | 카테고리별 0/1 컬럼 |
| kmhas | K-MHaS (text + label) | label 0~8 |
| kosbi | KoSBi json | sentence_label 이 unsafe 인 것만 |

먼저 형식이 제대로 잡히는지 확인:

```bash
python -m rag.cli inspect data/*
```

`감지 형식: generic` 에 `변환된 문서 0개` 가 나오면 필드 이름을 못 알아본 것. 출력된 "필드" 줄을 알려주면 맞춰줄게.
강제로 지정하려면 `--format 파일명=kold` 처럼 쓴다.

## 2. 인덱스 만들기

```bash
# 실제용 (임베딩 모델, 첫 실행 때 모델 다운로드 ~2.3GB, GPU 있으면 자동 사용)
python -m rag.cli build data/* --out index

# 가벼운 한국어 모델로 빠르게
python -m rag.cli build data/* --out index --model jhgan/ko-sroberta-multitask

# 모델 없이 바로 (글자 n-gram TF-IDF, 테스트·오프라인용)
python -m rag.cli build data/* --out index --backend tfidf
```

- 예시 문장은 **출처 × 카테고리당 최대 1500개**만 샘플링한다 (`--max-per-cat`). 카테고리 균형도 맞고 인덱스도 작아진다. 0 이면 전부.
- KOLD에서 자동 추출한 표현은 3번 이상 나온 것만 사전에 넣는다 (`--min-lex-freq`).
  자동 추출분은 `index/lexicon_auto_review.json` 에 따로 저장되니까 **팀원이 검수**해서
  괜찮은 건 `data/lexicon_seed.json` 으로 옮기면 된다.

## 3. 검색

```bash
python -m rag.cli query --index index \
  --text "한숨 쉬는 그대에게, 투표로 답하세요" \
  --ocr "홍 어" \
  --suspect "말풍선 모양이 글자처럼 보임"
```

`--json` 붙이면 원본 결과(dict)가 나온다.

### 파이썬에서 (VLM 파이프라인에 붙이기)

```python
from rag import Retriever, to_prompt_context

rag = Retriever("index")

r = rag.retrieve(
    copy_text=카피문구,
    ocr_texts=[원본_OCR, 축소본_OCR, 이진화본_OCR],   # 숨은 형태 검출용 변형본 OCR도 같이
    image_description=vlm1차_이미지설명,
    suspicions=vlm1차_의심요소_리스트,
)
context = to_prompt_context(r)
final_prompt = f"{시스템_지시}\n\n{context}\n\n[분석 대상]\n문구: {카피문구}\n..."
```

### API 서버 (팀원이 HTTP로 붙을 때)

```bash
RAG_INDEX=index uvicorn rag.server:app --port 8000
```

- `POST /retrieve` body: `{"copy_text": "...", "ocr_texts": [...], "image_description": "...", "suspicions": [...]}`
  → 결과 + `prompt_context`
- `GET /lexicon/match?text=...`
- `GET /health`

## 사례 카드 형식

```json
{
  "사례명": "...",
  "발행주체": "공공기관 | 기업 | ...",
  "카테고리": ["지역"],
  "문제요소": "무엇이 왜 문제였는지 한 줄",
  "설명": "조금 더 자세히",
  "유형": "숨은 형태/중의적 표현 | 고정관념 | 직접 비하 | 상징·제스처 | ...",
  "관련 키워드": ["..."],
  "결과": "사과 및 회수",
  "날짜": "2026-01-01",
  "출처": "기사 URL"
}
```

## 카테고리 체계

지역 / 성별 / 성소수자 / 연령 / 인종·국적 / 종교 / 장애 / 정치 / 외모 / 학벌 / 직업·계층 / 기타혐오 / 욕설
(데이터셋마다 다른 라벨은 `rag/taxonomy.py` 에서 이 체계로 바꾼다)

## 주의

- `ambiguous: true` 표현(예: '홍어'는 음식이기도 함)은 매칭돼도 **맥락 확인 필요**로만 표시한다.
  수산물 광고의 '홍어'를 걸러내면 안 되니까 최종 판단은 VLM이 맥락을 보고 한다.
- 혐오 데이터셋 라이선스: UnSmile은 상업적 이용 시 별도 문의, KoSBi는 MIT, K-MHaS·APEACH는 CC BY-SA.

## 파이프라인 연동 (④ 맥락 검색)

입력과 출력은 모두 JSON이다. 코드에서 바로 부를 때:

```python
from rag.retriever import Retriever
r = Retriever("index")                 # 인덱스 폴더 (RAG_INDEX)
out = r.retrieve_json({
    "ocr_texts": ["홍어 택배 특가"],                       # OCR 글자
    "candidates": [{"id": "c1", "desc": "붉은 방사형 무늬", "source": "carbon"}],  # 탐지 후보 (desc만 사용)
    "date": "2026-08-14",                                  # 게시일 (선택)
    "country": "KR",                                       # 대상 국가 (선택)
})
```

출력: `{"evidence": [...], "category_vote": {...}}`
evidence 항목: `id`, `kind`(lexicon/case/example), `category`, `text`, `source`, `score`, `matched_from`(어느 입력에서 걸렸는지).

검색 대상: 표현 사전·사례 카드 ← 글자와 후보 설명 모두 / 예시 문장 ← 글자(OCR·문구)만.
사례 카드의 `날짜`(`08-15`, `08-13~08-16`)와 `국가`(`["KR"]`, 비우면 전 국가 공통)로 필터링한다.
게시일 ±3일(`date_window_days`)의 기념일 사례는 벡터 점수와 무관하게 포함된다.

CLI: `python -m rag.cli run payload.json --index index` / HTTP: `POST /evidence`
