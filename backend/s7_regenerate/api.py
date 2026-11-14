"""⑦ 수정안 이미지 API

  POST /api/approvals/{approval_id}/regenerations         수정 제안을 반영한 새 이미지 만들기 (최대 2분 정도)
  GET  /api/approvals/{approval_id}/regenerations         지금까지 만든 이미지 목록
  GET  /api/approvals/{approval_id}/regenerations/{file}  이미지 파일 (JPEG)
"""
from __future__ import annotations

import re
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.s1_input import api as _input_api
from backend.s7_regenerate.regenerate import RegenerateError, list_results, regenerate

router = APIRouter(tags=["regenerate"])
_FILE = re.compile(r"^\d{2,3}\.jpg$")


def _storage() -> Path:
    return _input_api._storage_dir().resolve()


def _view(approval_id: str, info: dict) -> dict:
    keep = ("file", "model", "quality", "seconds", "created_at", "fixes", "usage")
    return {**{k: info.get(k) for k in keep},
            "url": f"/api/approvals/{approval_id}/regenerations/{info['file']}"}


@router.get("/api/approvals/{approval_id}/regenerations")
def list_regenerations(approval_id: UUID) -> list[dict]:
    aid = str(approval_id)
    return [_view(aid, i) for i in reversed(list_results(_storage(), aid))]


@router.get("/api/approvals/{approval_id}/regenerations/{file}")
def regeneration_file(approval_id: UUID, file: str) -> FileResponse:
    root = _storage()
    path = (root / "regenerated" / str(approval_id) / file).resolve()
    if not _FILE.fullmatch(file) or root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="만든 이미지를 찾을 수 없습니다.")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.post("/api/approvals/{approval_id}/regenerations")
def create_regeneration(approval_id: UUID) -> dict:
    from backend.s1_input.analyze import _upload_pages   # 검사 이미지 찾는 규칙을 그대로 쓴다
    from backend.s6_approval.db import get_approval

    aid = str(approval_id)
    approval = get_approval(aid)
    if approval is None:
        raise HTTPException(status_code=404, detail="결재 데이터를 찾을 수 없습니다.")
    upload_id = (approval.get("verdict_snapshot") or {}).get("upload_id") or approval.get("upload_id")
    root, pages = _upload_pages(str(upload_id))
    if len(pages) != 1:
        raise HTTPException(status_code=422, detail="한 장짜리 이미지 업로드만 다시 만들 수 있습니다 (PDF 여러 쪽은 아직 안 됨).")
    page = pages[0]
    src = Path(page.get("original_image") or page.get("model_image") or "").resolve()
    if root not in src.parents or not src.is_file():
        raise HTTPException(status_code=404, detail="검사한 이미지를 찾을 수 없습니다.")
    try:
        info = regenerate(root, approval, src)
    except RegenerateError as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e
    return _view(aid, info)
