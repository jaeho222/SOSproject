"""① 입력 단계의 파일 업로드 API."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from backend.s2_preprocess import preprocess


router = APIRouter(tags=["input"])
SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


def _storage_dir() -> Path:
    """저장소 루트 기준 업로드 위치를 반환한다."""
    configured = os.getenv("STORAGE_DIR", "storage")
    path = Path(configured)
    if not path.is_absolute():
        # 앱 실행 위치에 좌우되지 않도록 프로젝트 루트를 기준으로 삼는다.
        path = Path(__file__).resolve().parents[2] / path
    return path


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)) -> dict:
    """PDF 또는 이미지를 저장하고 전처리 단계에 전달한다."""
    filename = Path(file.filename or "").name
    extension = Path(filename).suffix.lower()
    if not filename or extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"지원하지 않는 파일 형식입니다. 허용 형식: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
        )

    storage_dir = _storage_dir()
    storage_dir.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    size = 0
    try:
        # 업로드 임시 파일을 저장소 안에 두어 전처리 결과와 같은 파일시스템을 쓴다.
        with tempfile.NamedTemporaryFile(
            mode="wb", suffix=extension, prefix="upload_", dir=storage_dir, delete=False
        ) as destination:
            temp_path = Path(destination.name)
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="업로드 파일은 25MB 이하여야 합니다.")
                destination.write(chunk)

        try:
            result = await run_in_threadpool(
                preprocess, temp_path, output_root=storage_dir
            )
        except (ValueError, FileNotFoundError, OSError, RuntimeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return result
    finally:
        await file.close()
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
