"""데모 문서를 그린다. 모두 가상의 브랜드이고, 그린 요소의 위치를 그대로 '손으로 쓴 탐지 예시'로 저장한다.

python scripts/make_samples.py <한글 글꼴 파일>     # 결과는 samples/ 에 이미 들어 있다
"""

import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "samples"
FONT = sys.argv[1] if len(sys.argv) > 1 else "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
W, H = 1000, 1300


class Page:
    def __init__(self, number: int, background: str, scene: str):
        self.image = Image.new("RGB", (W, H), background)
        self.draw = ImageDraw.Draw(self.image)
        self.number, self.scene = number, scene
        self.texts, self.candidates = [], []

    def text(self, xy, words, size, fill, anchor="la", hints=None, note=None, small=False):
        font = ImageFont.truetype(FONT, size, index=1)
        self.draw.text(xy, words, font=font, fill=fill, anchor=anchor)
        box = self.draw.textbbox(xy, words, font=font, anchor=anchor)
        self.texts.append({"text": words, "bbox": self._bbox(box)})
        if note:
            self.mark("text", note, box, hints, words, small)

    def mark(self, category, note, box, hints=None, words=None, small=False):
        self.candidates.append(
            {
                "id": f"p{self.number}-c{len(self.candidates) + 1}",
                "page": self.number,
                "category": category,
                "description": note,
                "text": words,
                "bbox": self._bbox(box),
                "small_detail": small,
                "certain": True,
                "search_hints": hints or [],
                "sources": ["carbon"],
            }
        )

    def _bbox(self, box):
        x0, y0, x1, y1 = box
        return [round(y0 / H * 1000), round(x0 / W * 1000), round(y1 / H * 1000), round(x1 / W * 1000)]


def save(key: str, pages: list[Page]) -> None:
    first, rest = pages[0].image, [p.image for p in pages[1:]]
    if rest:
        first.save(OUT / f"{key}.pdf", save_all=True, append_images=rest, resolution=150)
    else:
        first.save(OUT / f"{key}.png")
    detect = {
        "request_id": key,
        "pages": [{"page": p.number, "scene": p.scene, "texts": p.texts} for p in pages],
        "candidates": [c for p in pages for c in p.candidates],
        "ocr_texts": [t["text"] for p in pages for t in p.texts],
    }
    (OUT / f"{key}.detect.json").write_text(json.dumps(detect, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sea_map(key: str, sea: str) -> None:
    p = Page(0, "#cfe6ea", "바다와 해안선을 단순하게 그린 기차여행 안내 포스터")
    d = p.draw
    coast = [(0, 330), (330, 330), (380, 460), (350, 580), (430, 700), (470, 840), (440, 960), (500, 1300), (0, 1300)]
    d.polygon(coast, fill="#f1ead8")
    d.line(coast[1:-1], fill="#8aa39b", width=5)
    d.rectangle((0, 0, W, 270), fill="#12464f")
    p.text((60, 62), "해돋이 기차여행", 92, "#ffffff")
    p.text((62, 186), "물마루여행 겨울 특별 노선, 매주 토요일 출발", 34, "#cfe6ea")
    rail = [(150, 1200), (240, 1040), (300, 860), (330, 700), (345, 560)]
    d.line(rail, fill="#c2492f", width=9, joint="curve")
    for (x, y), name in zip([rail[0], rail[2], rail[4]], ["남쪽역", "모래역", "해맞이역"], strict=True):
        d.ellipse((x - 15, y - 15, x + 15, y + 15), fill="#ffffff", outline="#c2492f", width=6)
        p.text((x - 28, y), name, 30, "#33413f", anchor="rm")
    for y in range(420, 1240, 90):
        for x in range(560, 960, 130):
            d.arc((x, y, x + 60, y + 26), 200, 340, fill="#9cc7cf", width=4)
    d.rectangle((600, 690, 940, 800), fill="#cfe6ea")
    p.text((770, 745), sea, 62, "#1f6472", anchor="mm", note="지도의 바다 위에 적힌 바다 이름", hints=["지도", sea])
    d.ellipse((800, 330, 920, 450), fill="#e8a33d")
    p.mark("object", "바다 위에 떠 있는 노란 원", (800, 330, 920, 450), ["해돋이"])
    save(key, [p])


def serum() -> None:
    a = Page(0, "#f5f3f0", "화장품 병 하나를 가운데 둔 리플릿 표지")
    a.draw.rectangle((0, 0, W, 26), fill="#3f5b46")
    a.text((70, 90), "보드레랩", 40, "#3f5b46")
    a.text((70, 170), "로즈 앰플 세럼", 96, "#24302a")
    a.text((72, 300), "인쇄용 리플릿 1/2", 30, "#6b756f")
    a.draw.rounded_rectangle((380, 560, 620, 1120), 36, fill="#b8685a")
    a.draw.rectangle((440, 430, 560, 560), fill="#24302a")
    a.draw.rectangle((410, 760, 590, 940), fill="#f5f3f0")
    a.text((500, 850), "AMPOULE", 30, "#24302a", anchor="mm")
    a.mark("object", "붉은빛 병에 검은 뚜껑이 달린 화장품 용기", (380, 430, 620, 1120), ["앰플", "세럼"])
    b = Page(1, "#f5f3f0", "큰 숫자와 막대그래프가 있는 리플릿 안쪽 면")
    b.draw.rectangle((0, 0, W, 26), fill="#3f5b46")
    b.text((70, 110), "잊지 말자, 더 깊게 침투", 74, "#24302a", note="쪽 위쪽에 큰 글씨로 적힌 문구", hints=["침투"])
    b.text((64, 250), "625%", 300, "#b8685a", note="쪽 가운데를 차지하는 큰 숫자와 퍼센트 기호", hints=["625", "6.25"])
    b.text((72, 640), "사용 전후 흡수량 비교 (가상의 수치)", 34, "#6b756f")
    for i, (h, name) in enumerate([(70, "사용 전"), (440, "사용 후")]):
        x = 150 + i * 330
        b.draw.rectangle((x, 1180 - h, x + 200, 1180), fill="#3f5b46" if i else "#b9c2ba")
        b.text((x + 100, 1215), name, 32, "#24302a", anchor="mm")
    save("serum", [a, b])


def tumbler() -> None:
    p = Page(0, "#fbe3a1", "텀블러 두 개를 나란히 둔 여름 행사 포스터")
    p.text((70, 80), "무더위엔 시원하게!", 92, "#203a5c")
    p.text((72, 215), "여름 한정 텀블러 1+1 이벤트", 48, "#203a5c", note="위쪽의 행사 안내 문구", hints=["1+1"])
    for x, color in ((230, "#2f7fa3"), (560, "#e2673f")):
        p.draw.rounded_rectangle((x, 470, x + 210, 1060), 40, fill=color)
        p.draw.rounded_rectangle((x - 16, 420, x + 226, 500), 24, fill="#ffffff")
        p.draw.line((x + 130, 250 + 60, x + 110, 430), fill="#203a5c", width=14)
    p.mark("object", "흰 뚜껑과 빨대가 달린 파란색과 주황색 텀블러 두 개", (214, 310, 786, 1060), ["텀블러"])
    p.text((500, 1180), "모람컵 7월 10일부터", 40, "#203a5c", anchor="mm")
    save("tumbler", [p])


def halloween() -> None:
    p = Page(0, "#2b2233", "호박 모양 쿠키를 그린 행사 포스터")
    p.text((500, 130), "핼러윈 파티 나이트", 92, "#f28c28", anchor="mm", note="맨 위의 행사 이름", hints=["핼러윈"])
    p.text(
        (500, 240),
        "10월 29일 단 하루, 호박 쿠키 증정",
        46,
        "#ffffff",
        anchor="mm",
        note="행사 날짜와 증정품 안내",
        hints=["10월 29일"],
    )
    for cx, cy, r in ((500, 680, 230), (220, 1010, 120), (790, 1010, 120)):
        for k in (-0.55, 0, 0.55):
            p.draw.ellipse((cx + k * r - r * 0.62, cy - r * 0.8, cx + k * r + r * 0.62, cy + r * 0.8), fill="#f28c28")
        p.draw.rectangle((cx - r * 0.08, cy - r * 1.05, cx + r * 0.08, cy - r * 0.7), fill="#5a7d3a")
        for s in (-1, 1):
            ex = cx + s * r * 0.4
            p.draw.polygon(
                [(ex, cy - r * 0.35), (ex - r * 0.18, cy - r * 0.05), (ex + r * 0.18, cy - r * 0.05)], fill="#2b2233"
            )
        teeth = [
            (cx + math.cos(t) * r * 0.62, cy + r * 0.1 + math.sin(t) * r * 0.4)
            for t in (i * math.pi / 8 for i in range(9))
        ]
        p.draw.polygon(teeth, fill="#2b2233")
    p.mark("object", "눈과 입을 파낸 주황색 호박 모양 세 개", (90, 440, 920, 1130), ["호박", "핼러윈"])
    p.text((500, 1230), "너른과자점", 38, "#ffffff", anchor="mm")
    save("halloween", [p])


def festival() -> None:
    p = Page(0, "#e9efe2", "접시와 젓가락을 그린 음식 축제 안내문")
    p.draw.rectangle((0, 0, W, 330), fill="#4a5d2e")
    p.text((70, 70), "남도 맛 축제", 104, "#ffffff")
    p.text((74, 222), "너른들 광장, 10월 9일부터 사흘 동안", 38, "#e9efe2")
    p.draw.ellipse((190, 460, 810, 1080), fill="#ffffff", outline="#c9d2bd", width=10)
    for i, color in enumerate(("#c96f5b", "#e8d9b0", "#8f3f36")):
        for j in range(4):
            x, y = 330 + j * 90, 620 + i * 110
            p.draw.rounded_rectangle((x, y, x + 74, y + 84), 14, fill=color)
    p.draw.line((850, 430, 900, 1090), fill="#7a5a36", width=14)
    p.draw.line((890, 430, 925, 1090), fill="#7a5a36", width=14)
    p.text((500, 1190), "홍어 삼합 시식 코너 운영", 58, "#33401f", anchor="mm")
    save("festival", [p])
    (OUT / "festival.detect.json").unlink()  # 이 문서는 모델 키 없이 실제로 돌려 실패를 보여 준다


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    sea_map("sea-map-1", "일본해")
    sea_map("sea-map-2", "동해")
    serum()
    tumbler()
    halloween()
    festival()
