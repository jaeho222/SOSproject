"""① 입력: 올린 파일이 받을 수 있는 것인지 확인하고 저장한다.

확장자만 보지 않고 파일 앞부분(시그니처)도 본다. 내용이 깨졌는지는 ② 전처리가 확인한다.
"""

from __future__ import annotations

from pathlib import Path
from typing import BinaryIO

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
SUPPORTED = (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif")


class UploadError(ValueError):
    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


def check_signature(suffix: str, head: bytes) -> bool:
    return {
        ".pdf": b"%PDF-" in head,
        ".png": head.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": head.startswith(b"\xff\xd8\xff"),
        ".jpeg": head.startswith(b"\xff\xd8\xff"),
        ".webp": head[:4] == b"RIFF" and head[8:12] == b"WEBP",
        ".heic": head[4:8] == b"ftyp",
        ".heif": head[4:8] == b"ftyp",
    }.get(suffix, False)


def save_upload(name: str, stream: BinaryIO, folder: Path) -> Path:
    """folder/source.<확장자>로 저장한다. 문제가 있으면 UploadError를 던지고 파일을 남기지 않는다."""
    suffix = Path(name).suffix.lower()
    if suffix not in SUPPORTED:
        raise UploadError("PDF, PNG, JPG, WEBP, HEIC 파일만 올릴 수 있어요.", 415)
    head = stream.read(1024)
    if not head:
        raise UploadError("빈 파일이에요. 다른 파일을 골라 주세요.", 422)
    if not check_signature(suffix, head):
        raise UploadError(f"파일 내용이 {suffix[1:].upper()} 형식이 아니에요. 원본을 다시 저장해 올려 주세요.", 422)
    folder.mkdir(parents=True, exist_ok=True)
    path, size, chunk = folder / f"source{suffix}", 0, head
    try:
        with path.open("wb") as out:
            while chunk:
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise UploadError("파일은 25MB까지 올릴 수 있어요.", 413)
                out.write(chunk)
                chunk = stream.read(1024 * 1024)
    except UploadError:
        path.unlink(missing_ok=True)
        raise
    return path
