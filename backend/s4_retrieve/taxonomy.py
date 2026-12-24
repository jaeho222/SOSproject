"""통합 카테고리 체계.

데이터셋마다 라벨 이름이 달라서(UnSmile '여성/가족', K-MHaS 'origin', KOLD 'gender-female' 등)
모두 아래 CATEGORIES 중 하나 이상으로 바꿔서 저장한다.
"""

CATEGORIES = [
    "지역",  # 지역·출신지 비하 (전라도, 경상도, 지방 등)
    "성별",  # 여성/남성 비하, 성 고정관념
    "성소수자",
    "연령",  # 노인, 청년, 어린이 비하
    "인종/국적",  # 인종, 국적, 민족, 이주민
    "종교",
    "장애",
    "정치",
    "외모",
    "학벌",  # 학교·학력 비하
    "직업/계층",
    "기타혐오",
    "욕설",
]

# 키워드 → 카테고리. 위에서부터 먼저 맞는 것이 우선이므로 구체적인 것을 앞에 둔다.
_KEYWORDS = [
    (
        "성소수자",
        [
            "성소수자",
            "성적 지향",
            "성적지향",
            "성정체성",
            "lgbt",
            "queer",
            "gay",
            "lesbian",
            "homosexual",
            "transgender",
            "sexual orientation",
            "퀴어",
            "동성애",
            "트랜스",
        ],
    ),
    ("장애", ["장애", "disab", "handicap"]),
    ("학벌", ["학벌", "학력", "학교", "대학", "education", "school", "university"]),
    (
        "연령",
        [
            "연령",
            "나이",
            "노인",
            "청년",
            "어린이",
            "세대",
            "age",
            "elder",
            "senior",
            "old",
            "young",
            "teen",
            "youth",
            "generation",
        ],
    ),
    (
        "지역",
        [
            "지역",
            "출신지",
            "지방",
            "region",
            "origin",
            "local",
            "province",
            "jeolla",
            "gyeongsang",
            "전라",
            "경상",
            "충청",
            "강원",
            "제주",
        ],
    ),
    (
        "인종/국적",
        [
            "인종",
            "국적",
            "민족",
            "이주",
            "외국인",
            "조선족",
            "race",
            "ethnic",
            "national",
            "foreign",
            "immigra",
            "chinese",
            "japanese",
            "korean-chinese",
            "black",
            "white",
            "asian",
            "indian",
        ],
    ),
    (
        "종교",
        ["종교", "religion", "christian", "muslim", "islam", "buddhis", "church", "기독", "이슬람", "불교", "천주"],
    ),
    (
        "성별",
        ["성별", "여성", "남성", "가족", "gender", "female", "male", "women", "men", "feminis", "페미", "엄마", "아빠"],
    ),
    ("정치", ["정치", "politic", "progressive", "conservative", "진보", "보수"]),
    ("외모", ["외모", "신체", "physical", "appearance", "body"]),
    ("직업/계층", ["직업", "계층", "빈곤", "occupation", "class", "poor", "socioeconomic"]),
    ("욕설", ["욕설", "악플", "profan", "swear", "curse"]),
    ("기타혐오", ["기타", "other", "misc"]),
]


def map_category(label) -> list[str]:
    """임의의 라벨 문자열(또는 리스트)을 통합 카테고리 리스트로 변환."""
    if label is None:
        return []
    if isinstance(label, (list, tuple, set)):
        out = []
        for x in label:
            for c in map_category(x):
                if c not in out:
                    out.append(c)
        return out
    s = str(label).strip().lower()
    if not s or s in {"none", "null", "clean", "safe", "not_hate", "nan", "0", "false"}:
        return []
    if s in [c.lower() for c in CATEGORIES]:
        return [next(c for c in CATEGORIES if c.lower() == s)]
    for cat, kws in _KEYWORDS:
        if any(k in s for k in kws):
            return [cat]
    return ["기타혐오"]


# ---- 데이터셋별 고정 매핑 -------------------------------------------------

UNSMILE_COLUMNS = {
    "여성/가족": "성별",
    "남성": "성별",
    "성소수자": "성소수자",
    "인종/국적": "인종/국적",
    "연령": "연령",
    "지역": "지역",
    "종교": "종교",
    "기타 혐오": "기타혐오",
    "악플/욕설": "욕설",
}

# K-MHaS label index (HuggingFace jeanlee/kmhas_korean_hate_speech 기준)
KMHAS_LABELS = {
    0: "지역",  # origin: 출신 차별 (한국 데이터에선 대부분 지역 출신)
    1: "외모",  # physical
    2: "정치",  # politics
    3: "욕설",  # profanity
    4: "연령",  # age
    5: "성별",  # gender
    6: "인종/국적",  # race
    7: "종교",  # religion
    8: None,  # not_hate
}
KMHAS_NAMES = {
    "origin": "지역",
    "physical": "외모",
    "politics": "정치",
    "profanity": "욕설",
    "age": "연령",
    "gender": "성별",
    "race": "인종/국적",
    "religion": "종교",
}
