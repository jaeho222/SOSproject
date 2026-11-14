
"""⑥ 결재 — 독립 FastAPI 서버"""

from typing import Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.s6_approval.db import (
    create_approval,
    get_approval,
    get_approvals,
    update_approval,
)
from backend.shared.schemas.verdict import Verdict


app = FastAPI(title="SOS Approval API")

# 로컬 React 개발 서버 허용
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class DecisionRequest(BaseModel):
    action: Literal[
        "approved",
        "rejected",
        "revision_requested",
    ]
    reviewer_id: str
    comment: str = ""


@app.get("/api/approvals")
def list_approvals():
    return get_approvals()


@app.get("/api/approvals/{approval_id}")
def read_approval(approval_id: UUID):
    approval = get_approval(str(approval_id))

    if approval is None:
        raise HTTPException(
            status_code=404,
            detail="결재 데이터를 찾을 수 없습니다.",
        )

    return approval


@app.post("/api/approvals")
def register_approval(verdict: Verdict):
    return create_approval(verdict)


@app.post("/api/approvals/{approval_id}/decision")
def decide_approval(
    approval_id: UUID,
    request: DecisionRequest,
):
    if not request.reviewer_id.strip():
        raise HTTPException(
            status_code=422,
            detail="결재자 ID가 필요합니다.",
        )

    if (
        request.action in ("rejected", "revision_requested")
        and not request.comment.strip()
    ):
        raise HTTPException(
            status_code=422,
            detail="반려 또는 수정 요청 사유가 필요합니다.",
        )

    try:
        result = update_approval(
            approval_id=str(approval_id),
            action=request.action,
            reviewer_id=request.reviewer_id,
            comment=request.comment,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return result
