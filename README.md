# SOS — Sensor of Sensitivity

AI가 만든 마케팅 자료를, 맥락을 모르는 결재자도 승인 전에 확인할 수 있게.

이미지·PDF를 올리면 한국의 역사·사회·문화 맥락에서 논란이 될 만한 요소를 찾고, **출처가 있는 근거**와 함께 결재자에게 보여 줍니다. 근거를 찾지 못한 판단은 확정하지 않고 '추가 검토 필요'로 돌립니다.

## 아키텍처

![SOS 아키텍처](docs/architecture.png)

| 단계 | 하는 일 | 담당 | 폴더 |
|---|---|---|---|
| ① 입력 | 업로드 API · 업로드 화면 | 이기훈 | `backend/s1_input/`, `frontend/` |
| ② 전처리 | PNG 통일 · 장 분리 · 축소본 · 한국어 OCR (PaddleOCR) | 박소연 | `backend/s2_preprocess/` |
| ③ 탐지 | Gemini 4 Carbon 전체 점검 + 한국 특화 → 후보 합치기 → 작거나 불확실한 후보는 원본에서 잘라 확대 재확인 | 이주호 | `backend/s3_detect/` |
| ④ 맥락 검색 | 표현 사전 매칭 + bge-m3 벡터 검색, 게시일 ±3일 기념일, 맥락 DB는 Supabase | 전재호 | `backend/s4_retrieve/` |
| ⑤ 판결·검증 | Claude Opus 5.5 판결 → 근거 ID 검증 (근거 없으면 추가 검토 필요) | 장건희 | `backend/s5_judge/` |
| ⑥ 결재 | 결재 화면 · 결재 기록 | 박소연 | `backend/s6_approval/`, `frontend/approval/` |

- 단계 잇기: `backend/pipeline.py` — `run(파일)` 하나로 ②~⑤ 실행. OCR은 ③ 탐지와 동시에 돌린다.
- 단계 사이 주고받는 형식: `backend/shared/schemas/`
- 판결 결과: `위험 후보` / `추가 검토 필요` / `특이 위험 미발견`

## 실행

### 1. 환경 변수

```bash
cp .env.example .env    # 값 채우기 (커밋 금지)
```

| 변수 | 쓰는 곳 |
|---|---|
| `GEMINI_API_KEY` | ③ 탐지 |
| `ANTHROPIC_API_KEY` | ⑤ 판결 |
| `RAG_INDEX` | ④ 검색 인덱스 위치 (만드는 법: `backend/s4_retrieve/README.md`) |
| `SUPABASE_URL`, `SUPABASE_KEY` | ④ 맥락 DB (읽기 전용 anon 키, `.env.shared` 참고) |
| `STORAGE_DIR` | 업로드·전처리 파일 저장 위치 (기본 `storage/`) |
| `ZOOM_EFFORT` | ③ 확대 재확인 깊이, 기본 `low` (`high`로 바꾸면 더 꼼꼼하지만 느림) |

### 2. 의존성

```bash
pip install -r backend/s1_input/requirements.txt \
            -r backend/s2_preprocess/requirements.txt \
            -r backend/s4_retrieve/requirements.txt \
            -r backend/s5_judge/requirements.txt
```

### 3. 서버 (저장소 루트에서)

```bash
uvicorn backend.s1_input.server:app --port 8000
```

| API | 설명 |
|---|---|
| `GET /health` | 상태 확인 |
| `POST /upload` | 업로드 + ② 전처리만 |
| `POST /analyze` | 업로드 한 번으로 ②~⑤ 판결까지 (이미지 1장 약 2분) |

`POST /analyze` (multipart): `file` 필수, `text`·`post_date`(YYYY-MM-DD)·`channel`·`target_country`(기본 KR) 선택
→ `{document_id, verdict, candidates, evidence, timings, warnings}`. `candidates[].bbox`는 0~1000 비율 좌표 `[y0, x0, y1, x1]`.

```bash
curl -F "file=@poster.png" -F "post_date=2026-05-18" localhost:8000/analyze
```

### 4. 프론트

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173 , API 주소는 VITE_API_URL (기본 http://localhost:8000)
```

### 서버 없이 한 장 돌려 보기

```bash
python backend/pipeline.py poster.png --date 2026-05-18 --out result.json
```

## 규칙

- API 키는 `.env`에만. `.env.example`을 복사해서 쓰고 커밋하지 않는다.
- main 에 바로 push 하지 않는다. 브랜치 → PR.
