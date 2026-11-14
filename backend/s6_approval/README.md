# ⑥ 결재 (s6_approval)

⑤ AI 판정에서 생성한 `Verdict`를 결재 대기 목록에 등록하고, 사람이 **승인 / 반려 / 수정 요청**을 결정하는 단계입니다. 결재 상태와 판정 결과 스냅샷을 Supabase에 보관하며, 결재 처리와 이력 기록은 DB RPC로 함께 수행합니다.

## 데이터 흐름

```text
⑤ judge() → Verdict
    ↓ POST /api/approvals
⑥ FastAPI → Supabase approvals (pending, verdict_snapshot)
    ↓ GET /api/approvals/{approval_id}
React /approval?id={approval_id}
    ↓ POST /api/approvals/{approval_id}/decision
Supabase RPC process_approval → approvals 갱신 + approval_history 기록
```

## 주요 파일

| 경로 | 역할 |
| --- | --- |
| `backend/s6_approval/api.py` | 독립 FastAPI 앱과 결재 REST API |
| `backend/s6_approval/db.py` | Supabase 조회·생성·RPC 처리 |
| `backend/s6_approval/tests/test_approval.py` | 결재 API 테스트 코드 |
| `backend/s6_approval/tests/test_db.py` | DB 연동 테스트 코드 |
| `backend/shared/schemas/verdict.py` | ⑤·⑥ 사이의 `Verdict` 데이터 계약 |
| `frontend/approval/ApprovalContainer.jsx` | 결재 조회 및 처리 요청 연결 |
| `frontend/approval/ApprovalPage.jsx` | 결재 내용 표시와 액션 UI |
| `frontend/approval/approval.css` | 결재 화면 스타일 |
| `frontend/src/main.jsx` | `/approval` 진입 분기 |
| `frontend/vite.config.js` | 개발 서버의 `/api` 프록시 |

## 환경 설정

저장소 루트 기준:

- `.env.shared`: `SUPABASE_URL` (팀 공용 설정)
- `.env`: `SUPABASE_SECRET_KEY` (서버 전용 비밀키)

`db.py`는 `.env.shared`를 읽은 뒤 `.env`를 `override=True`로 불러옵니다. 비밀키를 Git에 커밋하거나 React 코드에 포함하지 마세요. **결재 API는 현재 로그인·권한 검증을 수행하지 않으므로 인증 없이 외부에 공개하지 마세요.**

필요한 Python 의존성에는 `fastapi`, `uvicorn`, `python-dotenv`, `supabase`, `pydantic`가 있습니다. 팀 공용 환경 또는 프로젝트의 의존성 관리 방식에 따라 설치하세요.

## 로컬 실행

저장소 루트에서 백엔드를 실행합니다.

```bash
cd ~/context-check
uvicorn backend.s6_approval.api:app --host 127.0.0.1 --port 8000
```

다른 터미널에서 프론트엔드를 실행합니다.

```bash
cd ~/context-check/frontend
npm install
npm run dev
```

브라우저에서 `http://localhost:5173/approval?id={approval_id}`로 접속합니다. 개발 환경에서 Vite가 `/api` 요청을 백엔드로 전달하도록 설정되어 있습니다. SSH 원격 서버에서 실행하는 경우 브라우저 접근을 위한 포트 포워딩이 별도로 필요할 수 있습니다.

## API 명세

| 메서드 | 경로 | 기능 |
| --- | --- | --- |
| `GET` | `/api/approvals` | 전체 결재 목록 조회 (`created_at` 내림차순) |
| `GET` | `/api/approvals/{approval_id}` | UUID로 결재 상세 조회; 없으면 404 |
| `POST` | `/api/approvals` | `Verdict`를 받아 `pending` 결재 생성 |
| `POST` | `/api/approvals/{approval_id}/decision` | 결재 처리 및 이력 기록 |

### 결재 생성

`POST /api/approvals`의 요청 본문은 **`backend/shared/schemas/verdict.py`의 전체 `Verdict` JSON**입니다. 필드 이름과 필수 여부는 해당 Pydantic 모델을 기준으로 합니다.

결재 생성 시 DB에 다음 값이 저장됩니다.

```json
{
  "upload_id": "<Verdict.upload_id>",
  "status": "pending",
  "verdict_snapshot": "<Verdict 전체 JSON 객체>"
}
```

위 예시의 `verdict_snapshot` 표기는 설명용입니다. 실제로는 문자열이 아니라 `verdict.model_dump(mode="json")` 결과인 JSON 객체가 저장됩니다. API 응답은 생성된 `approvals` 행입니다. 응답의 `id`를 결재 화면 이동에 사용합니다.

### 결재 처리

`POST /api/approvals/{approval_id}/decision`

```json
{
  "action": "revision_requested",
  "reviewer_id": "test-reviewer",
  "comment": "문구 수정 후 다시 제출해 주세요."
}
```

- `action`: `approved`, `rejected`, `revision_requested` 중 하나
- `reviewer_id`: 공백이 아닌 문자열 필수
- `comment`: 승인 시 생략 가능, 반려·수정 요청 시 공백이 아닌 사유 필수
- 형식·검증 오류: 422
- DB 처리: `process_approval` RPC에 위 값 전달

## Supabase 데이터

### `approvals`

코드에서 사용하는 주요 필드:

| 필드 | 용도 |
| --- | --- |
| `id` | 결재 UUID |
| `upload_id` | 업로드 식별자 |
| `status` | `pending` / `approved` / `rejected` / `revision_requested` |
| `verdict_snapshot` | 결재 생성 당시의 전체 AI 판정 결과 (JSON) |
| `reviewer_id` | 결재 처리자 |
| `comment` | 결재 의견 |
| `created_at`, `updated_at` | 생성·수정 시각 |

### `approval_history`

결재 처리 이력을 저장하는 테이블입니다. `db.py`가 직접 INSERT하지 않고 Supabase의 `process_approval` RPC가 결재 상태 변경과 함께 기록합니다. RPC 및 테이블 정의는 배포 대상 Supabase에 별도로 준비되어 있어야 합니다.

## ⑤ → ⑥ 연동 예시

⑤의 최종 `Verdict`를 얻은 뒤 **백엔드에서** ⑥ API로 전송합니다.

```python
import requests

# verdict: backend.shared.schemas.verdict.Verdict 인스턴스
response = requests.post(
    "http://127.0.0.1:8000/api/approvals",
    json=verdict.model_dump(mode="json"),
    timeout=15,
)
response.raise_for_status()
approval = response.json()
approval_id = approval["id"]

# 프론트엔드 결재 화면: /approval?id={approval_id}
```

위 예시는 API 호출 형태를 설명합니다. `requests`는 이 예시를 실행할 때만 필요하며, 실제 통합 시에는 팀의 HTTP 클라이언트 또는 서버 내부 호출 방식을 선택하면 됩니다.

## 검증 현황

- 결재 생성·조회 및 React 화면 표시 확인
- 승인 → `approved` 저장 확인
- 반려 → `rejected` 저장 확인
- 수정 요청 → `revision_requested` 저장 확인
- 승인 이력의 `approval_history` 기록 확인
- **미검증:** 실제 ⑤ Claude 판정 출력으로 생성·결재하는 통합 테스트, ①~⑥ 전체 E2E, 반려·수정 요청 이력의 개별 확인

## 통합 전 확인 사항

1. ⑤ 결과를 `POST /api/approvals`에 전달할 담당 단계 결정
2. ①에서 생성한 `upload_id`를 ⑤·⑥까지 일관되게 유지
3. 독립 FastAPI 앱을 메인 백엔드에 통합하는 방식 결정
4. 프론트엔드 라우팅(`/approval?id=...`)과 기존 화면의 연결 방식 합의
5. 실제 서비스에서는 인증·결재 권한 검증 및 비밀키 접근 제한 구현

