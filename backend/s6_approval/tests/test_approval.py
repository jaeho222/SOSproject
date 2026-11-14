"""⑥ 결재 처리 단위 테스트 — 실제 Supabase DB 변경 없음"""

from unittest.mock import MagicMock, patch

from backend.s6_approval.db import update_approval


def test_approve():
    mock_client = MagicMock()
    mock_response = MagicMock()

    mock_response.data = {
        "id": "test-approval-id",
        "status": "approved",
    }

    mock_client.rpc.return_value.execute.return_value = mock_response

    with patch(
        "backend.s6_approval.db.get_supabase",
        return_value=mock_client,
    ):
        result = update_approval(
            approval_id="test-approval-id",
            action="approved",
            reviewer_id="test-reviewer",
            comment="테스트 승인",
        )

    assert result["status"] == "approved"

    mock_client.rpc.assert_called_once_with(
        "process_approval",
        {
            "p_approval_id": "test-approval-id",
            "p_action": "approved",
            "p_reviewer_id": "test-reviewer",
            "p_comment": "테스트 승인",
        },
    )


def test_reject_without_comment():
    try:
        update_approval(
            approval_id="test-approval-id",
            action="rejected",
            reviewer_id="test-reviewer",
            comment="",
        )
    except ValueError as error:
        assert "사유" in str(error)
    else:
        raise AssertionError("반려 사유가 없으면 오류가 발생해야 합니다.")