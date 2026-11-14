# SOS — Sensor of Sensitivity

AI가 만든 마케팅 자료를, 맥락을 모르는 결재자도 승인 전에 확인할 수 있게.

SOS는 AI로 만든 마케팅 이미지·PDF가 한국의 역사·사회·문화 맥락에서 논란이 될 위험이 있는지, 사람이 승인하기 전에 점검합니다. 이미지 속 요소를 찾고, 맥락 DB에서 **출처가 있는 근거**를 찾아 판결과 함께 결재자에게 보여 줍니다. 검색 결과에 실제로 있는 근거 ID로 뒷받침되지 않은 지적은 확정하지 않고 '추가 검토 필요'로 돌립니다. 판결은 세 가지 중 하나입니다.

- `위험 후보` — 검증된 근거가 붙은 지적이 있음
- `추가 검토 필요` — 근거가 확인되지 않았거나, 어느 단계가 실패함 (실패를 '미발견'으로 넘기지 않음)
- `특이 위험 미발견`

## 아키텍처

![SOS 아키텍처](docs/architecture.png)

| 단계 | 하는 일 | 담당 | 폴더 |
|---|---|---|---|
| ① 입력 | 업로드 API(PDF·JPG·PNG·WEBP·HEIC, 25MB 이하) · 업로드 화면 | 이기훈 | `backend/s1_input/`, `frontend/src/` |
| ② 전처리 | PNG 통일 · PDF 장 분리 · 모델 입력용 축소본(긴 변 1536px) · 한국어 OCR(PaddleOCR) | 박소연 | [`backend/s2_preprocess/`](backend/s2_preprocess/README.md) |
| ③ 탐지 | Gemini 4 Carbon으로 **전체 점검**과 **한국 특화 점검**을 동시에 실행 → 후보 합치기 → 글자가 아니면서 작거나 불확실한 후보(쪽당 최대 6개)는 원본에서 잘라 2배 확대해 재확인. 확대 재확인 깊이는 `ZOOM_EFFORT`(기본 `low`) | 이주호 | `backend/s3_detect/` |
| ④ 맥락 검색 | 표현 사전 글자 매칭 + bge-m3 벡터 검색(사례 카드·혐오 예시 문장) + 게시일 ±3일 기념일 · 대상 국가 필터. ③의 `search_hints`도 검색어로 사용. 사례·표현 사전·기념일은 Supabase 맥락 DB에서 읽음 | 전재호 | [`backend/s4_retrieve/`](backend/s4_retrieve/README.md) |
| ⑤ 판결·검증 | Claude Opus 5.5 판결 → 코드 검증(인용한 근거 ID가 모두 ④ 결과에 있어야 '위험 후보', 아니면 '추가 검토 필요') · 되돌리기 어려운 채널은 위험도 한 단계 상향 | 장건희 | [`backend/s5_judge/`](backend/s5_judge/README.md) |
| ⑥ 결재 | 판결을 Supabase `approvals`에 결재 대기로 등록 → 결재 화면(`/approval?id=…`)에서 승인·반려·수정 요청 → `process_approval` RPC가 상태 변경과 `approval_history` 기록을 한 번에 처리 | 박소연 | [`backend/s6_approval/`](backend/s6_approval/README.md), `frontend/approval/` |

- 단계 잇기: `backend/pipeline.py`의 `run()` 하나로 ②~⑤ 실행. ② OCR은 ③ 탐지와 동시에 돌린다.
- 단계 사이 데이터 형식: `backend/shared/schemas/` (`preprocessed` · `candidates` · `evidence` · `verdict`)
- 어느 단계가 실패해도 예외로 멈추지 않고 `warnings`에 이유를 남긴다. ③이 실패하면 후보 없이 ⑤로 넘어가 '추가 검토 필요'가 나온다. ③ 두 경로 중 하나나 ④ 검색이 실패해 보지 못한 부분이 있으면 '특이 위험 미발견'으로 끝내지 않고 '추가 검토 필요'로 바꾸며, 이유를 `verdict.notes`에 남긴다. (② 전처리 실패만 오류로 응답 — 파일 자체를 못 읽은 경우)

## 처리 흐름

```text
프론트 업로드
  → POST /analyze  (① 저장 + ② 전처리)
  → pipeline.run:  ③ 탐지 ∥ ② OCR  →  ④ 맥락 검색  →  ⑤ 판결·검증
  → ⑥ create_approval  (Supabase approvals 에 pending 으로 등록)
  → 응답의 approval_id
  → 업로드 화면에 판결·경고·근거 표시
  → '결재 화면으로 이동' /approval?id=<approval_id>
  → 승인 / 반려 / 수정 요청  (POST /api/approvals/{id}/decision)
```

업로드 화면(`frontend/src/App.jsx`)에서 파일과 게시 정보(문구·게시일·채널·대상 국가)를 입력하고 검사하면 `POST /analyze`로 ①~⑥을 실행합니다. 약 2~5분 동안 분석 중 안내가 보이며, 완료 후 판결·근거와 결재 화면 링크를 표시합니다. 결재 등록이 실패하거나 서버에 결재 키가 없어도 분석 결과와 경고를 확인할 수 있습니다. 파일이나 게시 정보를 바꾸면 이전 결과를 지우고, 이전 파일의 늦은 응답은 무시합니다. (`/approval`에 `id` 없이 들어가면 첫 번째 대기 건을 보여 줍니다.)

## 실행

모든 명령은 저장소 루트에서 실행합니다.

### 1. 환경 변수

```bash
cp .env.example .env    # 값 채우기. .env 는 커밋 금지
```

| 변수 | 파일 | 쓰는 곳 |
|---|---|---|
| `GEMINI_API_KEY` | `.env` | ③ 탐지 |
| `ANTHROPIC_API_KEY` | `.env` | ⑤ 판결 |
| `RAG_INDEX` | `.env` | ④ 검색 인덱스 위치 (기본 `storage/rag_index`) |
| `SUPABASE_URL`, `SUPABASE_KEY` | `.env.shared` (저장소에 포함) | ④ 맥락 DB 읽기. `SUPABASE_KEY`는 읽기 전용 anon 키 |
| `SUPABASE_SECRET_KEY` | `.env` | ⑥ 결재 DB 쓰기. **서버 전용 비밀 키 — 커밋하거나 프론트 코드에 넣지 않는다.** 없으면 판결은 나오고 결재 등록만 건너뜀 |
| `STORAGE_DIR` | `.env` | 업로드·전처리 파일 저장 위치 (기본 `storage`) |
| `ZOOM_EFFORT` | `.env` (선택) | ③ 확대 재확인 깊이. 기본 `low`, `medium`·`high`는 더 느림 |
| `JUDGE_EFFORT` | `.env` (선택) | ⑤ 판결 effort. 기본 `medium` |

### 2. 의존성

```bash
pip install -r requirements.txt    # ①~⑥ 전 단계 한 번에 (각 폴더 requirements.txt 를 묶은 것)
```

④ 검색 인덱스는 각자 한 번 만들어야 합니다. 인덱스가 없으면 ④는 기념일만 찾고 사례·표현 사전 검색 없이 진행합니다. 만드는 법(데이터셋 위치, GPU 옵션)은 [`backend/s4_retrieve/README.md`](backend/s4_retrieve/README.md)를 봅니다.

```bash
cd backend && python -m s4_retrieve.context_db.build_index --device cuda   # GPU 없으면 --device 빼기
```

### 3. 서버

```bash
uvicorn backend.s1_input.server:app --port 8000
```

서버 하나가 `/upload`, `/analyze`, `/api/approvals…`, `/health`를 모두 제공합니다. (`supabase` 패키지가 없으면 결재 API만 빠지고 서버는 뜹니다.)

### 4. 프론트

```bash
cd frontend
npm install
npm run dev     # http://localhost:5173
```

- 업로드 화면: `http://localhost:5173/`
- 결재 화면: `http://localhost:5173/approval?id=<approval_id>`
- 기본적으로 같은 출처의 `/analyze`, `/api`를 호출하며, 개발 서버의 Vite 프록시가 `http://127.0.0.1:8000`으로 전달합니다.
- API 서버가 다른 주소라면 `frontend/.env`에 `VITE_API_URL=http://localhost:8000`처럼 지정합니다. 업로드와 결재 화면 모두 같은 API 주소를 사용합니다. 배포 시에는 프론트와 같은 출처에서 `/analyze`, `/api`를 프록시하거나, 빌드할 때 `VITE_API_URL`을 설정하고 서버의 CORS 허용 출처도 맞춥니다.

### 서버 없이 한 장 돌려 보기 (CLI)

```bash
python backend/pipeline.py image.png --date 2026-05-18 --out result.json
```

`--text "문구"`, `--channel`, `--no-ocr`, `--no-zoom` 옵션이 있습니다. CLI는 ⑥ 결재 등록을 하지 않습니다.

## API

| 메서드 · 경로 | 설명 |
|---|---|
| `GET /health` | 상태 확인 `{"ok": true}` |
| `POST /upload` | 업로드 + ② 전처리만. 전처리 결과(문서 ID, 쪽별 이미지 경로) 반환 |
| `POST /analyze` | 업로드 한 번으로 ②~⑤ 판결 + ⑥ 결재 등록 |
| `GET /api/approvals` | 결재 목록 (`created_at` 내림차순) |
| `GET /api/approvals/{id}` | 결재 한 건 (판결 스냅샷 포함) |
| `POST /api/approvals` | `Verdict` JSON을 받아 결재 대기 등록 (`/analyze`가 내부에서 같은 일을 함) |
| `POST /api/approvals/{id}/decision` | 승인 · 반려 · 수정 요청 |

### `POST /analyze`

multipart 필드:

| 필드 | 필수 | 설명 |
|---|---|---|
| `file` | 예 | PDF 또는 이미지 |
| `text` | | 마케팅 문구 |
| `post_date` | | 게시일 `YYYY-MM-DD` (기념일 검색에 사용). 없는 날짜면 422 |
| `channel` | | 게시 채널 (`현수막`, `옥외광고` 등 일부 채널은 위험도 상향) |
| `target_country` | | 대상 국가, 기본 `KR` |

응답: `{document_id, verdict, candidates, evidence, timings, warnings, approval_id}`

- `verdict`: 결재 화면에 보여 줄 판결 (`backend/shared/schemas/verdict.py`)
- `candidates`: ③ 탐지 결과 객체 `{request_id, pages, candidates, ocr_texts}`. 후보 목록은 `candidates.candidates[]`이고, 각 `bbox`는 0~1000 비율 좌표 `[y0, x0, y1, x1]`
- `approval_id`: ⑥ 결재 대기 id. `SUPABASE_SECRET_KEY`가 없거나 등록에 실패하면 `null`이고 `warnings`에 이유가 남음

```bash
curl -F "file=@poster.png" -F "post_date=2026-05-18" localhost:8000/analyze
```

### `POST /api/approvals/{id}/decision`

```json
{ "action": "revision_requested", "reviewer_id": "reviewer-1", "comment": "문구 수정 후 다시 제출해 주세요." }
```

- `action`: `approved` | `rejected` | `revision_requested`
- `reviewer_id`: 필수
- `comment`: 반려·수정 요청일 때 필수 (없으면 422)

## 테스트

import 방식이 단계마다 달라서 폴더별로 실행합니다. 아래 테스트는 모델 API를 부르지 않습니다(모델·OCR·DB 호출은 가짜로 바꾸거나 TF-IDF 인덱스 사용).

```bash
# 저장소 루트에서
python -m pytest backend/tests          # pipeline.run · POST /analyze 연결
                                       # test_full_workflow.py: PNG/WEBP/2페이지 PDF → ②~⑤ → ⑥ 등록·조회·세 가지 결재
python -m pytest backend/s1_input       # 업로드 API
python -m pytest backend/s6_approval/tests   # 결재 처리 (Supabase 호출은 가짜)

# backend 폴더에서
cd backend
python -m pytest s2_preprocess s3_detect s4_retrieve s5_judge
```

- ② 테스트는 로컬 PaddleOCR을 실제로 돌립니다 (처음엔 모델 다운로드).
- ④ 테스트는 `.env.shared`가 있으면 Supabase 맥락 DB를 **읽습니다** (쓰기 없음).
- `backend/tests/test_full_workflow.py`는 실제 변환·후보 병합·로컬 TF-IDF 검색·판결 검증·결재 API/DB 어댑터를 실행합니다. OCR·탐지/판결 모델 응답과 Supabase 전송만 대역으로 바꾸므로 키나 공용 DB 없이 실행됩니다. 실제 모델의 판단 품질·PaddleOCR·운영 DB 연결을 검증하는 테스트는 아닙니다.

브라우저 흐름은 Playwright(Chromium)로 검사합니다. 아래 테스트는 분석·결재 HTTP 응답을 대역으로 바꿉니다.

```bash
cd frontend
npm ci
npx playwright install chromium
npm run test:e2e    # 업로드→결재→승인, 등록 실패, 서버 오류, 이전 응답 무시 등
npm run build
```

> **주의 — `backend/s6_approval/tests/test_db.py`를 `python`으로 직접 실행하면 공용 Supabase DB에 결재 건을 새로 만듭니다.** pytest로 돌릴 때는 실행되지 않습니다. 시연 전에는 직접 실행하지 마세요.

## 측정 결과

실제 논란 사례 이미지로 ②~⑤ 끝까지 돌린 결과입니다. 이미지 1장에 약 2분 걸리고, ③ 탐지 시간에 따라 더 길어지기도 합니다 (아래 98~331초).

| 사례 | 판결 | 시간 | 비고 |
|---|---|---|---|
| 스타벅스 탱크데이 (게시일 5/18) | 위험 후보 · high 2건 | CLI 115초 / API 129초 | |
| 선관위 홍어 | 위험 후보 · high 1건 (+ 추가 검토 필요 1건) | 98초 | #11(③ `search_hints`를 ④ 검색에 사용) 반영 후. 반영 전에는 근거를 못 찾아 추가 검토 필요 (109초) |
| PIA 파리 광고 | 위험 후보 | 331초 | |

⑥까지: 탱크데이를 `/analyze`로 돌려 결재가 자동 등록되고, 결재 화면에서 판결이 보이며, 승인하면 상태가 `승인 완료`로 바뀌는 것까지 확인했습니다.

맥락 DB(Supabase): 86건 — 사례 27 · 표현 사전 44 · 기념일 15. 모든 항목에 출처가 있습니다.

## 알려진 한계 · 다음 작업

- **결재 API 인증 없음:** 로그인·권한 검증이 없으므로 외부에 공개하지 않는다
- **결재 DB 스키마가 저장소에 없음:** `approvals` · `approval_history` 테이블과 `process_approval` RPC는 Supabase에만 있음
- **④ 테스트 1건 실패:** `test_benign_copy_has_no_evidence`가 게시일 2026-09-01로 검사하는데, Supabase 기념일 `08-29 경술국치일`이 ±3일 안에 들어와 근거가 붙음 (로컬 `calendar.json`에는 없는 항목이라 Supabase를 읽을 때만 실패)
- **이미 처리된 결재를 다시 처리하면 500:** RPC가 막지만(`already processed`) API가 409 대신 500으로 돌려줌

## 규칙

- API 키는 `.env`에만 둔다. `.env.example`을 복사해서 쓰고 커밋하지 않는다.
- main 에 바로 push 하지 않는다. 브랜치 → PR.
