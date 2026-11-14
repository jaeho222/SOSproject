
from backend.s6_approval.db import (
    get_approvals,
    update_approval,
)


def main():
    approvals = get_approvals()

    pending = [
        item for item in approvals
        if item["status"] == "pending"
    ]

    if not pending:
        print("결재 대기 데이터가 없습니다.")
        return

    approval = pending[0]

    result = update_approval(
        approval_id=approval["id"],
        action="approved",
        reviewer_id="test-reviewer",
        comment="검토 완료, 승인합니다.",
    )

    print("결재 처리 성공!")
    print("결재 ID:", result["id"])
    print("변경 상태:", result["status"])


if __name__ == "__main__":
    main()
