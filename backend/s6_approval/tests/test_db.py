
"""⑥ 결재 DB 저장 테스트"""

from backend.shared.schemas.verdict import Verdict, Finding, Location, SourceRef
from backend.s6_approval.db import create_approval, get_approvals


def main():
    # ⑤ Claude가 전달했다고 가정하는 테스트 판결
    verdict = Verdict(
        upload_id="test-upload-001",
        overall="위험 후보",
        approver_summary="광고 문구에서 차별적 표현이 발견되어 검토가 필요합니다.",
        findings=[
            Finding(
                id="finding-001",
                status="위험 후보",
                risk_level="high",
                confidence="medium",
                title="차별적 표현 사용",
                problem="특정 연령대를 배제하는 표현이 포함되어 있습니다.",
                explanation="광고 문구가 특정 연령층에 대한 부정적 인식을 유발할 가능성이 있습니다.",
                evidence=[
                    SourceRef(
                        id="source-001",
                        title="테스트용 검토 근거",
                        source="테스트 데이터",
                    )
                ],
                candidate_ids=["candidate-001"],
                locations=[
                    Location(
                        candidate_id="candidate-001",
                        page=1,
                        bbox=[100, 200, 300, 700],
                    )
                ],
                suggestion="연령과 무관한 중립적인 표현으로 수정하세요.",
            )
        ],
        model="test-model",
        effort="test",
    )

    # ① 결재 대기 데이터 저장
    result = create_approval(verdict)

    print("결재 데이터 저장 성공!")
    print("결재 ID:", result["id"])
    print("업로드 ID:", result["upload_id"])
    print("결재 상태:", result["status"])

    # ② 저장된 결재 목록 확인
    approvals = get_approvals()
    print("전체 결재 건수:", len(approvals))


if __name__ == "__main__":
    main()
