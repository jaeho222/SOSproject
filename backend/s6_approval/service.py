"""⑥ 결재: 승인·반려·수정 요청과 이력.

결정은 문서를 잠근 채 상태를 바꾸고 이력을 남긴다. 둘 중 하나만 저장되는 일은 없다.
이력에는 결재자가 본 판결 전체를 함께 남겨, 나중에 '무엇을 보고 승인했는지' 알 수 있게 한다.
"""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy.orm import Session

from app.models import ApprovalEvent, Review

Action = Literal["approved", "rejected", "revision_requested"]
NO_RISK = "특이 위험 미발견"


class DecisionError(ValueError):
    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


def decide(
    session: Session, review_id: uuid.UUID, action: Action, reviewer: str, comment: str, analysis_no: int
) -> Review:
    reviewer, comment = reviewer.strip(), comment.strip()
    if not reviewer:
        raise DecisionError("결재자 이름을 적어 주세요.", 422)
    review = session.get(Review, review_id, with_for_update=True, populate_existing=True)
    if review is None:
        raise DecisionError("문서를 찾을 수 없어요.", 404)
    if review.status != "pending":
        raise DecisionError("이미 처리됐거나 분석 중인 문서예요. 새로고침해서 확인해 주세요.", 409)
    if review.analysis_no != analysis_no:
        raise DecisionError("보고 있는 동안 분석 결과가 바뀌었어요. 새로고침해서 다시 확인해 주세요.", 409)
    if reviewer == review.requester:
        raise DecisionError("올린 사람은 자기 문서를 결재할 수 없어요.", 422)
    if action != "approved" and not comment:
        raise DecisionError("반려나 수정 요청은 이유를 적어 주세요.", 422)
    if action == "approved" and review.verdict["overall"] != NO_RISK and not comment:
        raise DecisionError(f"'{review.verdict['overall']}' 문서를 승인하려면 이유를 적어 주세요.", 422)
    review.status = action
    session.add(
        ApprovalEvent(review_id=review.id, action=action, actor=reviewer, comment=comment, snapshot=review.verdict)
    )
    session.commit()
    return review
