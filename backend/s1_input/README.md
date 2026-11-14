# ① 입력 API

입력 API는 FastAPI의 `UploadFile`을 사용하므로 multipart 폼 파서가 필요합니다.

프로젝트 루트에서 입력 API와 전처리 의존성을 설치하고 서버를 실행합니다.

```bash
python -m pip install -r backend/s1_input/requirements.txt
uvicorn backend.s1_input.server:app --reload --port 8000
```

서버 상태는 `GET /health`에서 확인할 수 있습니다. `POST /upload`로 PDF 또는 지원 이미지 파일을 전송합니다.
