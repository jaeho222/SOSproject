"""⑤ 최종 판결: 탐지 후보 + RAG 근거 + 게시 정보를 받아 Opus 5.5로 판단한다.

흐름
1. 이미지(축소본 + 확대 조각)와 후보·근거·게시 정보를 한 요청에 담는다
2. 모델은 구조화 출력(JUDGE_OUTPUT_SCHEMA)으로 판단을 돌려준다
3. verify.py가 근거 ID를 검사하고 채널 가중을 적용해 Verdict를 만든다
4. 모델이 거절하거나 출력이 잘리면 '추가 검토 필요'로 돌려준다 (절대 '특이 위험 미발견'으로 넘기지 않음)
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

from shared.schemas.candidates import Candidates  # noqa: E402
from shared.schemas.evidence import Evidence  # noqa: E402
from shared.schemas.verdict import Verdict  # noqa: E402

from s5_judge.clients.claude import ClaudeJudgeClient, JudgeClient  # noqa: E402
from s5_judge.verify import verify  # noqa: E402

PROMPT_PATH = Path(__file__).parent / "prompts" / "judge.md"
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


def build_content(meta: JudgeMeta, candidates: Candidates, evidence: Evidence) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = []
    for i, path in enumerate(meta.image_paths):
        content.append({"type": "text", "text": f"[페이지 {i} 전체 이미지]"})
        content.append(_image_block(path))
    for c in candidates.items:
        if c.crop_path:
            content.append({"type": "text", "text": f"[후보 {c.id} 확대 조각]"})
            content.append(_image_block(c.crop_path))

    post_info = {
        "문구": meta.text,
        "게시 예정일": meta.post_date,
        "채널": meta.channel,
        "대상 국가": meta.target_country,
        "이미지 OCR": candidates.ocr_texts,
    }
    cand = [c.model_dump(exclude={"crop_path"}, exclude_none=True) for c in candidates.items]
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


def _fallback_verdict(meta: JudgeMeta, client: JudgeClient, reason: str, refused: bool = False,
                      category: Optional[str] = None) -> Verdict:
    return Verdict(
        upload_id=meta.upload_id,
        overall="추가 검토 필요",
        approver_summary="자동 판결을 완료하지 못했습니다. 담당자가 직접 검토해 주세요.",
        findings=[],
        model=client.model,
        effort=client.effort,
        refused=refused,
        refusal_category=category,
        notes=[reason],
    )


def judge(meta: JudgeMeta, candidates: Candidates, evidence: Evidence,
          client: Optional[JudgeClient] = None) -> Verdict:
    client = client or ClaudeJudgeClient()
    result = client.complete(load_system_prompt(), build_content(meta, candidates, evidence), JUDGE_OUTPUT_SCHEMA)

    if result.stop_reason == "refusal":
        return _fallback_verdict(meta, client, f"모델이 판결을 거절함 (분류: {result.refusal_category})",
                                 refused=True, category=result.refusal_category)
    if result.output is None:
        return _fallback_verdict(meta, client, f"판결 출력이 비었거나 잘림 (stop_reason={result.stop_reason})")

    verdict = verify(
        raw=result.output,
        meta_channel=meta.channel,
        upload_id=meta.upload_id,
        candidates=candidates,
        evidence=evidence,
        model=result.model,
        effort=client.effort,
    )
    if result.fallback_used:
        verdict.notes.append(f"주 모델이 거절해 {result.model}이 대신 판결함")
    return verdict
