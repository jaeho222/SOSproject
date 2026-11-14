
"""⑥ 결재 — Supabase DB 연결"""

import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

ROOT = Path(__file__).resolve().parents[2]

# 팀 공용 설정
load_dotenv(ROOT / ".env.shared")

# 백엔드 전용 비밀 설정
load_dotenv(ROOT / ".env", override=True)


def get_supabase():
    url = os.environ["SUPABASE_URL"]
    key = os.environ["SUPABASE_SECRET_KEY"]

    return create_client(url, key)



def get_approvals():
    """전체 결재 목록 조회"""
    client = get_supabase()

    response = (
        client.table("approvals")
        .select("*")
        .order("created_at", desc=True)
        .execute()
    )

    return response.data


def get_approval(approval_id: str):
    """특정 결재 한 건 조회"""
    client = get_supabase()

    response = (
        client.table("approvals")
        .select("*")
        .eq("id", approval_id)
        .maybe_single()
        .execute()
    )

    return response.data if response else None



def create_approval(verdict):
    """⑤ Verdict를 ⑥ 결재 대기 목록에 등록한다."""
    client = get_supabase()

    data = {
        "upload_id": verdict.upload_id,
        "status": "pending",
        "verdict_snapshot": verdict.model_dump(mode="json"),
    }

    response = (
        client.table("approvals")
        .insert(data)
        .execute()
    )

    return response.data[0]


from typing import Literal

ApprovalAction = Literal[
    "approved",
    "rejected",
    "revision_requested",
]



def update_approval(
    approval_id: str,
    action: ApprovalAction,
    reviewer_id: str,
    comment: str = "",
):
    """결재 처리 + 이력 저장을 하나의 트랜잭션으로 실행"""

    if action not in ("approved", "rejected", "revision_requested"):
        raise ValueError("올바르지 않은 결재 처리입니다.")

    if not reviewer_id.strip():
        raise ValueError("결재자 ID가 필요합니다.")

    if action in ("rejected", "revision_requested") and not comment.strip():
        raise ValueError("반려 또는 수정 요청 시 사유가 필요합니다.")

    client = get_supabase()

    response = client.rpc(
        "process_approval",
        {
            "p_approval_id": approval_id,
            "p_action": action,
            "p_reviewer_id": reviewer_id,
            "p_comment": comment,
        },
    ).execute()

    return response.data


if __name__ == "__main__":
    approvals = get_approvals()
    print("Supabase 연결 성공!")
    print("결재 목록:", approvals)
