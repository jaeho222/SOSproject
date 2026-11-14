"""⑤ 최종 판결: 탐지 후보 + RAG 근거 + 게시 정보를 받아 Opus 5.5로 판단한다.

흐름
1. 이미지(축소본 + 확대 조각)와 후보·근거·게시 정보를 한 요청에 담는다
2. 모델은 구조화 출력(JUDGE_OUTPUT_SCHEMA)으로 판단을 돌려준다
3. verify.py가 근거 ID를 검사하고 채널 가중을 적용해 Verdict를 만든다
4. 거절·잘림·호출 실패(타임아웃·연결)·출력 해석 실패는 모두 '추가 검토 필요'로 돌려준다
   (예외를 밖으로 던지지 않고, 절대 '특이 위험 미발견'으로 넘기지 않음)

입력 형식: candidates는 ③ 탐지 출력 dict, evidence는 ④ retrieve_json() 출력 dict를 그대로 넘기면 된다.
(s5_judge/inputs.py가 ⑤ 내부 형식으로 바꾼다)
"""
from __future__ import annotations

import base64
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from shared.schemas.verdict import Verdict  # noqa: E402

from s5_judge.clients.claude import ClaudeJudgeClient, JudgeClient  # noqa: E402
from s5_judge.inputs import (  # noqa: E402
    InputFormatError, JudgeCandidates, JudgeEvidence, parse_candidates, parse_evidence,
)
from s5_judge.verify import verify  # noqa: E402

PROMPT_PATH = Path(__file__).parent / "prompts" / "judge.md"
# 판결 프롬프트의 <탐지_후보>에 넣는 ③ 필드 (PR #5 리뷰에서 ③ 담당과 맞춤)
PROMPT_CANDIDATE_FIELDS = {
    "id", "category", "description", "text", "sources", "page", "bbox",
    "small_detail", "certain", "zoom_note",
}
MEDIA_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}

_LEVEL = {"type": "string", "enum": ["high", "medium", "low"]}
JUDGE_OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "problem": {"type": "string"},
                    "explanation": {"type": "string"},
                    "risk_level": _LEVEL,
                    "confidence": _LEVEL,
                    "candidate_ids": {"type": "array", "items": {"type": "string"}},
                    "evidence_ids": {"type": "array", "items": {"type": "string"}},
                    "suggestion": {"type": "string"},
                },
                "required": [
                    "title", "problem", "explanation", "risk_level",
                    "confidence", "candidate_ids", "evidence_ids", "suggestion",
                ],
                "additionalProperties": False,
            },
        },
        "approver_summary": {"type": "string"},
    },
    "required": ["findings", "approver_summary"],
    "additionalProperties": False,
}


@dataclass
class JudgeMeta:
    """판결에 필요한 게시 정보. pipeline.py가 ① UploadRequest에서 채워 넘긴다."""

    upload_id: str
    text: Optional[str] = None  # 사용자가 입력한 문구
    post_date: Optional[str] = None  # YYYY-MM-DD
    channel: Optional[str] = None  # SNS, 현수막, 인쇄물, 방송 ...
    target_country: str = "KR"
    image_paths: list[str] = field(default_factory=list)  # 페이지별 축소본 경로


def load_system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def _image_block(path: str) -> dict[str, Any]:
    p = Path(path)
    media_type = MEDIA_TYPES.get(p.suffix.lower())
    if media_type is None:
        raise ValueError(f"지원하지 않는 이미지 형식: {path}")
    data = base64.standard_b64encode(p.read_bytes()).decode("utf-8")
    return {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}}


def build_content(meta: JudgeMeta, candidates: JudgeCandidates, evidence: JudgeEvidence) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = []
    for i, path in enumerate(meta.image_paths):
        content.append({"type": "text", "text": f"[페이지 {i} 전체 이미지]"})
        content.append(_image_block(path))
    for c in candidates.candidates:
        if c.crop_path:
            content.append({"type": "text", "text": f"[후보 {c.id} 확대 조각 · 페이지 {c.page}]"})
            content.append(_image_block(c.crop_path))

    post_info = {
        "문구": meta.text,
        "게시 예정일": meta.post_date,
        "채널": meta.channel,
        "대상 국가": meta.target_country,
        "이미지 OCR": candidates.ocr_texts,
    }
    # 판결 모델에는 ③이 '보이는 것'으로 기록한 필드만 넘긴다 (허용 목록).
    # search_hints처럼 ④ 검색용 해석 필드는 판결 근거로 쓰지 않는다 (판결은 RAG 근거로만).
    cand = [c.model_dump(include=PROMPT_CANDIDATE_FIELDS, exclude_none=True) for c in candidates.candidates]
    evid = [e.model_dump(exclude={"score"}, exclude_none=True) for e in evidence.evidence]
    content.append({
        "type": "text",
        "text": (
            "<게시_정보>\n" + json.dumps(post_info, ensure_ascii=False, indent=2) + "\n</게시_정보>\n\n"
            "<탐지_후보>\n" + json.dumps(cand, ensure_ascii=False, indent=2) + "\n</탐지_후보>\n\n"
            "<근거>\n" + json.dumps(evid, ensure_ascii=False, indent=2) + "\n</근거>\n\n"
            "위 자료로 판단해 지정된 JSON 형식으로만 답하세요."
        ),
    })
    return content


def _fallback_verdict(meta: JudgeMeta, model: str, effort: str, reason: str, refused: bool = False,
                      category: Optional[str] = None) -> Verdict:
    return Verdict(
        upload_id=meta.upload_id,
        overall="추가 검토 필요",
        approver_summary="자동 판결을 완료하지 못했습니다. 담당자가 직접 검토해 주세요.",
        findings=[],
        model=model,
        effort=effort,
        refused=refused,
        refusal_category=category,
        notes=[reason],
    )


def judge(meta: JudgeMeta, candidates: Any, evidence: Any,
          client: Optional[JudgeClient] = None) -> Verdict:
    """candidates: ③ 출력 dict 또는 JudgeCandidates / evidence: ④ 출력 dict 또는 JudgeEvidence.

    어떤 실패가 나도 예외를 던지지 않고 '추가 검토 필요' Verdict를 돌려준다.
    """
    model = getattr(client, "model", None) or "claude-opus-5-5"
    effort = getattr(client, "effort", None) or "medium"
    # 1) 앞 단계 응답 형식 검사 — 검색·탐지 실패를 '0건'으로 읽지 않도록 모델 호출 전에 확인
    if candidates is None and meta.image_paths:
        return _fallback_verdict(meta, model, effort,
                                 "앞 단계 입력 형식 오류: 이미지 자료인데 ③ 탐지 결과가 없음 (탐지 실패 가능)")
    try:
        cands = parse_candidates(candidates)
        evid = parse_evidence(evidence)
    except InputFormatError as e:
        return _fallback_verdict(meta, model, effort, f"앞 단계 입력 형식 오류: {e}")
    except Exception as e:  # 안전망: 변환 중 예상 못 한 오류도 밖으로 던지지 않는다
        return _fallback_verdict(meta, model, effort, f"앞 단계 입력 형식 오류: {type(e).__name__}: {e}")

    # 2) 모델 호출
    try:
        client = client or ClaudeJudgeClient()
        model, effort = client.model, client.effort
        result = client.complete(load_system_prompt(), build_content(meta, cands, evid), JUDGE_OUTPUT_SCHEMA)
    except Exception as e:  # 이미지 파일 없음, 키 누락, 재시도 소진 후 타임아웃·연결 실패 등
        return _fallback_verdict(meta, model, effort, f"판결 호출 실패: {type(e).__name__}: {e}")

    if result.stop_reason == "refusal":
        return _fallback_verdict(meta, result.model, effort,
                                 f"모델이 판결을 거절함 (분류: {result.refusal_category})",
                                 refused=True, category=result.refusal_category)
    if result.output is None:
        return _fallback_verdict(meta, result.model, effort,
                                 f"판결 출력이 비었거나 잘렸거나 해석할 수 없음 (stop_reason={result.stop_reason})")

    try:
        verdict = verify(
            raw=result.output,
            meta_channel=meta.channel,
            upload_id=meta.upload_id,
            candidates=cands,
            evidence=evid,
            model=result.model,
            effort=effort,
        )
    except Exception as e:  # 출력 형식은 맞지만 값이 예상 밖인 경우
        return _fallback_verdict(meta, result.model, effort, f"판결 검증 실패: {type(e).__name__}: {e}")
    if result.fallback_used:
        verdict.notes.append(f"주 모델이 거절해 {result.model}이 대신 판결함")
    return verdict
