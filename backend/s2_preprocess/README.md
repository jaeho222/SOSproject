# ② 전처리 모듈 (Preprocessing)

PDF 및 이미지 파일을 AI 모델이 처리할 수 있는 PNG 형식으로 변환하고, 한국어 OCR을 통해 텍스트와 위치 정보를 추출하는 모듈입니다.

## 1. 주요 기능

- PDF 페이지별 PNG 변환 (기본 200 DPI)
- PNG, JPG, JPEG, WEBP, HEIC, HEIF 이미지 지원
- EXIF 이미지 방향 보정
- 투명 이미지의 알파 채널을 흰색 배경에 합성하여 RGB로 변환
- 모델 입력용 이미지 리사이즈 (긴 변 최대 1536px)
- PaddleOCR 기반 한국어 텍스트 추출
- OCR 텍스트, confidence, bbox 추출
- 전처리 및 OCR 결과 JSON 저장

## 2. 실행 환경

- Python 3.11
- Linux
- PaddleOCR 3.7.0
- PaddlePaddle 3.3.1 (CPU 버전)

현재 검증된 환경은 CPU 추론 환경이며, GPU 실행은 검증하지 않았습니다.

## 3. 의존성 설치

프로젝트 루트에서 실행합니다.

```bash
python -m pip install -r backend/s2_preprocess/requirements.txt
```

PaddlePaddle GPU 버전은 CUDA 및 운영체제에 따라 설치 방법이 달라질 수 있으므로 별도로 설정해야 합니다.

## 4. 사용 방법

프로젝트 루트에서 Python을 실행합니다.

```python
from backend.s2_preprocess import preprocess, run_document_ocr

# 1. 이미지 변환 및 리사이즈
result = preprocess("storage/uploads/example.jpg")

# 2. OCR 실행
result = run_document_ocr(result)

# 3. 결과 활용
for page in result["pages"]:
    print(page["original_image"])   # 원본 해상도 PNG
    print(page["model_image"])      # 모델 입력용 PNG
    print(page["ocr"]["full_text"]) # OCR 텍스트
```

## 5. 출력 구조

```text
storage/
└── doc_<문서ID>/
    ├── original/
    │   └── page_001.png
    ├── model/
    │   └── page_001_model.png
    ├── preprocessed.json
    └── ocr_result.json
```

PDF가 여러 페이지인 경우 페이지별 이미지가 각각 생성됩니다.

### 주요 출력 필드

| 필드 | 설명 |
|---|---|
| `document_id` | 문서별 고유 ID |
| `pages` | 페이지별 전처리 결과 |
| `original_image` | 원본 해상도 PNG 경로 |
| `model_image` | 모델 입력용 PNG 경로 |
| `original_size` | 원본 이미지 크기 |
| `model_size` | 모델 이미지 크기 |
| `ocr.full_text` | 전체 OCR 텍스트 |
| `ocr.blocks` | 개별 OCR 텍스트 영역 |
| `ocr.blocks[].confidence` | OCR 인식 신뢰도 |
| `ocr.blocks[].bbox` | 원본 이미지 기준 bbox |

## 6. 다른 모듈과의 연동

**① 입력 → ② 전처리**

`preprocess(file_path)`에 업로드된 파일 경로를 전달합니다.

**② 전처리 → ③ 이미지 탐지**

`model_image`를 모델 입력에 사용합니다. 축소 이미지에서 얻은 bbox는 `bbox_to_original()`로 원본 좌표로 변환할 수 있습니다.

**② 전처리 → ④ RAG**

`run_document_ocr()` 실행 후 `ocr.full_text`와 `ocr.blocks`를 사용할 수 있습니다.

OCR 실행 전에는 `ocr=None`입니다.

## 7. 주의사항

- OCR bbox는 원본 이미지의 픽셀 좌표 기준입니다.
- OCR과 이미지 탐지는 별도 실행 가능하지만 실제 병렬 처리는 상위 파이프라인에서 구현해야 합니다.
- 첫 OCR 실행 시 모델 다운로드가 필요할 수 있습니다.
- OCR 정확도는 입력 이미지의 품질과 글자 크기에 따라 달라질 수 있습니다.
- OCR 실패 시 현재 구현은 예외를 발생시키며, 페이지별 부분 실패 처리는 지원하지 않습니다.

## 8. 테스트

개발 환경에서 프로젝트 루트 기준으로 실행합니다.

```bash
python -m pytest backend/s2_preprocess/tests/ -v
```

개발 서버에서 10개 테스트가 통과했습니다. 테스트 파일은 별도로 관리 중이며 현재 저장소에 포함되지 않을 수 있습니다.