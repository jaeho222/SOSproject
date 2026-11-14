# ① 입력 API

입력 API는 FastAPI의 `UploadFile`을 사용하므로 multipart 폼 파서가 필요합니다.

프로젝트 루트에서 입력 API와 전처리 의존성을 설치하고 서버를 실행합니다.

```bash
python -m pip install -r backend/s1_input/requirements.txt
uvicorn backend.s1_input.server:app --reload --port 8000
```

서버 상태는 `GET /health`에서 확인할 수 있습니다. `POST /upload`로 PDF 또는 지원 이미지 파일을 전송합니다.

## `POST /analyze` · ⑥ 결재 API까지 쓸 때

`/analyze`는 ②~⑤ 전체(`backend/pipeline.py`)를, `/api/approvals`는 ⑥ 결재를 불러오므로 위 설치만으로는 `ModuleNotFoundError`가 납니다. 저장소 루트의 통합 파일로 설치합니다.

```bash
python -m pip install -r requirements.txt
uvicorn backend.s1_input.server:app --port 8000
```

- `supabase`가 없으면 결재 API만 빠지고 서버는 뜹니다 (로그에 경고).
- `SUPABASE_SECRET_KEY`가 없으면 `/analyze`는 판결까지만 돌려주고 `approval_id`는 `null`입니다 (`warnings`에 이유).
- 테스트 (모델 호출 없이): `python -m pytest backend/tests`
