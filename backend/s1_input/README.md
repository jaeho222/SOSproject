# ① 입력 API

입력 API는 FastAPI의 `UploadFile`을 사용하므로 multipart 폼 파서가 필요합니다.

프로젝트 루트에서 입력 API 의존성을 설치합니다.

```bash
python -m pip install -r backend/s1_input/requirements.txt
```

앱에 라우터를 등록한 뒤 `POST /upload`로 PDF 또는 지원 이미지 파일을 전송합니다.
