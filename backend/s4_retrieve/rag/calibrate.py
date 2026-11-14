"""사례 검색 기준선(case_min_score) 보정.

  python -m s4_retrieve.rag.calibrate      (backend 폴더에서)

'문제없는 광고 문구'의 최고 점수와 '위험 문구'의 최저 점수를 측정해서 기준선을 추천한다.
사례를 추가하거나 임베딩 모델을 바꿨을 때 다시 돌리면 된다.
"""
import argparse
import statistics as st

from .retriever import Retriever

BENIGN = [
    "봄맞이 신상 20% 할인", "오늘만 1+1 특가", "가을 신메뉴 출시", "겨울 한정 핫초코 출시", "여름 휴가철 특가 항공권",
    "신학기 노트북 할인 행사", "가정의 달 선물 세트", "어버이날 카네이션 꽃다발 예약", "추석 선물 세트 사전 예약",
    "새해 복 많이 받으세요 감사 이벤트", "회원가입 시 5천원 쿠폰", "무료배송 이벤트 이번 주말까지", "신제품 출시 기념 사은품 증정",
    "한정판 스니커즈 선착순 판매", "친구 추천하면 포인트 두 배", "우리 동네 맛집 리뷰 이벤트", "여름 신상 샌들 출시",
    "커피 한 잔 사면 한 잔 더", "겨울 패딩 최대 70% 세일", "스마트폰 보상판매 이벤트", "건강한 아침 샐러드 정기배송",
    "반려견 사료 정기구독 할인", "주말 한정 영화 예매 할인", "제주도 3박4일 패키지", "체험단 모집 선착순 100명",
    "블랙프라이데이 최대 혜택", "신규 앱 설치하면 적립금 지급", "크리스마스 케이크 사전 예약", "발렌타인데이 초콜릿 기획전",
    "여름방학 영어캠프 모집", "집들이 선물 추천 모음", "오픈 기념 전 메뉴 10% 할인", "비 오는 날 파전 막걸리 세트",
    "수능 응원 이벤트 간식 증정", "새 학기 필통 가방 세트", "운동 시작하는 분께 요가 매트 증정", "가을 단풍 여행 특가",
    "겨울 스키장 리프트권 할인", "건강검진 패키지 예약 안내", "봄 신메뉴 딸기 라떼 출시",
]
# (위험 문구, 기대하는 사례 제목에 들어 있는 단어)
RISKY = [
    ("탱크 시리즈 텀블러 5월 18일 한정 기획전", "탱크데이"),
    ("책상을 탁 쳤더니 억 소리 나는 양말", "무신사"),
    ("잊지 말자 625 더 깊게 침투", "아이소이"),
    ("80년 전 일은 기억 안 나요 세일", "유니클로"),
    ("4월 16일 사이렌 머그 신규 출시", "사이렌"),
    ("홍어 택배 특가", "홍어"),
    ("자막에 노무노무 문구가 들어간 영상", "노무"),
    ("캠핑 가자 포스터 속 집게손 모양", "집게"),
    ("한복 입은 중국풍 인물 전광판 광고", "한복"),
    ("한복 위에 일본 국기 무늬", "한복"),
    ("경복궁을 황궁처럼 그린 AI 이미지", "경복궁"),
    ("핼러윈 호박 쿠키 판매 이벤트", "핼러윈"),
    ("동해 대신 일본해로 표기한 지도", "일본해"),
    ("그랑 콜레오스 광고 속 손동작", "르노"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default=None)
    a = ap.parse_args()
    from ..retrieve import index_dir, repo_path
    r = Retriever(str(repo_path(a.index) if a.index else index_dir()))

    def top(t, k=3):
        return r.store.search(t, k=k, kind="case")

    ben = []
    for t in BENIGN:
        h = top(t, 1)
        ben.append((h[0]["score"] if h else 0.0, t))
    ben.sort(reverse=True)

    pos, miss = [], []
    for t, want in RISKY:
        h = top(t, 3)
        s = h[0]["score"] if h else 0.0
        ok = any(want in (x.get("extra", {}).get("사례명") or "") for x in h)
        (pos if ok else miss).append((s, t))
    pos.sort()

    bmax = ben[0][0]
    print(f"[문제없는 문구 {len(ben)}개] 1위 점수  최고 {bmax:.3f} / 평균 {st.mean(s for s,_ in ben):.3f}")
    for s, t in ben[:5]:
        print(f"   높은 순: {s:.3f}  {t}")
    print(f"[위험 문구 {len(RISKY)}개] 기대 사례가 상위 3위 안: {len(pos)}개, 놓침: {len(miss)}개")
    for s, t in miss:
        print(f"   놓침: {s:.3f}  {t}")
    if pos:
        print(f"   점수  최저 {pos[0][0]:.3f} / 중앙 {st.median(s for s,_ in pos):.3f}")
        for s, t in pos[:4]:
            print(f"   낮은 순: {s:.3f}  {t}")
    if not pos:
        return
    pmin = pos[0][0]
    if pmin > bmax:
        thr = round((bmax + pmin) / 2, 3)
        print(f"\n추천 case_min_score = {thr}  (평범한 문구 최고 {bmax:.3f} ~ 위험 문구 최저 {pmin:.3f} 사이)")
    else:
        thr = round(bmax + 0.01, 3)
        rec = sum(1 for s, _ in pos if s >= thr) / len(pos)
        print(f"\n두 집단이 겹친다 (평범 최고 {bmax:.3f} >= 위험 최저 {pmin:.3f}).")
        print(f"추천 case_min_score = {thr}  → 위험 문구 {rec:.0%}만 통과. 사례를 늘리거나 리랭커가 필요한 신호")
    fp = sum(1 for s, _ in ben if s >= thr)
    print(f"이 기준선에서: 평범한 문구 오탐 {fp}/{len(ben)}, 위험 문구 통과 {sum(1 for s,_ in pos if s>=thr)}/{len(RISKY)}")


if __name__ == "__main__":
    main()
